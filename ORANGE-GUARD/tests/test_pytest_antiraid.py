from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

import cogs.antiraid as antiraid_module
from cogs.antiraid import AntiRaid


@pytest.mark.asyncio
async def test_extreme_join_threshold_locks_down_once_and_honors_cooldown(
    database, monkeypatch
) -> None:
    guild = SimpleNamespace(id=50, owner_id=1, text_channels=[])
    bot = SimpleNamespace(db=database)
    cog = AntiRaid(bot)
    lockdown = AsyncMock(return_value=(3, []))
    log_event = AsyncMock()
    monkeypatch.setattr(antiraid_module, "apply_guild_lockdown", lockdown)
    monkeypatch.setattr(antiraid_module, "log_security_event", log_event)
    await database.set_setting(guild.id, "security_level", "extreme")

    for user_id in range(10, 13):
        await cog.on_member_join(SimpleNamespace(guild=guild, id=user_id))
    lockdown.assert_not_awaited()

    await cog.on_member_join(SimpleNamespace(guild=guild, id=13))
    await cog.on_member_join(SimpleNamespace(guild=guild, id=14))

    lockdown.assert_awaited_once_with(guild, database)
    log_event.assert_awaited_once()
    assert log_event.await_args.args[2] == "anti_raid_lockdown"


@pytest.mark.asyncio
async def test_whitelisted_join_does_not_count_toward_raid_threshold(database, monkeypatch) -> None:
    guild = SimpleNamespace(id=51, owner_id=1, text_channels=[])
    bot = SimpleNamespace(db=database)
    cog = AntiRaid(bot)
    lockdown = AsyncMock(return_value=(0, []))
    monkeypatch.setattr(antiraid_module, "apply_guild_lockdown", lockdown)
    member_id = 20
    await database.add_whitelisted_user(guild.id, member_id, guild.owner_id)
    await database.set_setting(guild.id, "security_level", "extreme")

    await cog.on_member_join(SimpleNamespace(guild=guild, id=member_id))
    assert len(cog.joins[guild.id]) == 0
    lockdown.assert_not_awaited()
