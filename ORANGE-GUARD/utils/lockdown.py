import logging
from typing import Optional, Tuple

import discord

_MISSING = object()


async def lock_channel(
    channel: discord.TextChannel,
    db,
    reason: str,
) -> None:
    guild = channel.guild
    overwrite = channel.overwrites_for(guild.default_role)
    await db.save_lockdown_state(guild.id, channel.id, overwrite.send_messages)
    if overwrite.send_messages is not False:
        overwrite.send_messages = False
        await channel.set_permissions(guild.default_role, overwrite=overwrite, reason=reason)


async def restore_channel(
    channel: discord.TextChannel,
    db,
    previous_send_messages: object = _MISSING,
    reason: str = "Restore channel after lockdown",
) -> None:
    guild = channel.guild
    overwrite = channel.overwrites_for(guild.default_role)
    if previous_send_messages is _MISSING:
        saved = await _saved_value(db, guild.id, channel.id)
        if saved is not _MISSING:
            previous_send_messages = saved
        else:
            previous_send_messages = 1
    overwrite.send_messages = (
        None if previous_send_messages is None else bool(previous_send_messages)
    )
    await channel.set_permissions(guild.default_role, overwrite=overwrite, reason=reason)
    await db.delete_lockdown_state(guild.id, channel.id)


async def _saved_value(db, guild_id: int, channel_id: int):
    for row in await db.get_lockdown_states(guild_id):
        if int(row["channel_id"]) == channel_id:
            return row["previous_send_messages"]
    return _MISSING


async def apply_guild_lockdown(guild: discord.Guild, db) -> Tuple[int, list[str]]:
    locked = 0
    errors = []
    for channel in guild.text_channels:
        try:
            await lock_channel(channel, db, "Automatic anti-raid lockdown")
            locked += 1
        except (discord.Forbidden, discord.HTTPException) as exc:
            errors.append(f"#{channel.name}: {exc}")
            logging.error("Could not lock channel %s in guild %s: %s", channel.id, guild.id, exc)
    return locked, errors


async def restore_guild_lockdown(guild: discord.Guild, db) -> Tuple[int, list[str]]:
    restored = 0
    errors = []
    for row in await db.get_lockdown_states(guild.id):
        channel_id = int(row["channel_id"])
        channel = guild.get_channel(channel_id)
        if not isinstance(channel, discord.TextChannel):
            await db.delete_lockdown_state(guild.id, channel_id)
            continue
        try:
            await restore_channel(
                channel,
                db,
                row["previous_send_messages"],
                reason="Restore saved channel permissions after lockdown",
            )
            restored += 1
        except (discord.Forbidden, discord.HTTPException) as exc:
            errors.append(f"#{channel.name}: {exc}")
            logging.error("Could not restore channel %s in guild %s: %s", channel_id, guild.id, exc)
    return restored, errors
