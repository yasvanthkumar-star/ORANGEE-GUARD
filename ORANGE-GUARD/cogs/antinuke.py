import logging
import time
from collections import defaultdict, deque
from datetime import timedelta

import discord
from discord.ext import commands

from utils.logger import log_security_event
from utils.permissions import can_bot_moderate, is_exempt
from utils.security_config import get_security_level, get_security_profile


class AntiNuke(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.actions = defaultdict(deque)
        self.mitigation_cooldowns = {}

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel: discord.abc.GuildChannel) -> None:
        await self._identify_and_handle(
            channel.guild,
            discord.AuditLogAction.channel_delete,
            channel.id,
            "channel_deletion",
        )

    @commands.Cog.listener()
    async def on_guild_role_delete(self, role: discord.Role) -> None:
        await self._identify_and_handle(
            role.guild,
            discord.AuditLogAction.role_delete,
            role.id,
            "role_deletion",
        )

    @commands.Cog.listener()
    async def on_member_ban(self, guild: discord.Guild, user: discord.User) -> None:
        await self._identify_and_handle(
            guild, discord.AuditLogAction.ban, user.id, "mass_ban"
        )

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member) -> None:
        await self._identify_and_handle(
            member.guild, discord.AuditLogAction.kick, member.id, "mass_kick"
        )

    async def _identify_and_handle(
        self,
        guild: discord.Guild,
        action: discord.AuditLogAction,
        target_id: int,
        kind: str,
    ) -> None:
        await discord.utils.sleep_until(discord.utils.utcnow() + timedelta(seconds=1))
        try:
            async for entry in guild.audit_logs(limit=8, action=action):
                target = entry.target
                if getattr(target, "id", None) != target_id:
                    continue
                if (discord.utils.utcnow() - entry.created_at).total_seconds() > 15:
                    continue
                actor = entry.user
                if actor is None or (self.bot.user is not None and actor.id == self.bot.user.id):
                    return
                if await is_exempt(self.bot.db, guild, actor):
                    return
                await self._record_action(guild, actor, kind)
                return
        except (discord.Forbidden, discord.HTTPException) as exc:
            logging.error(
                "Could not inspect audit log for %s in guild %s: %s",
                kind,
                guild.id,
                exc,
            )

    async def _record_action(
        self, guild: discord.Guild, actor: discord.abc.User, kind: str
    ) -> None:
        now = time.monotonic()
        key = (guild.id, actor.id, kind)
        actions = self.actions[key]
        actions.append(now)
        while actions and now - actions[0] > 30:
            actions.popleft()

        profile = await get_security_profile(self.bot.db, guild.id)
        level = await get_security_level(self.bot.db, guild.id)
        if len(actions) < profile.nuke_actions:
            await log_security_event(
                self.bot,
                guild,
                kind,
                f"Verified audit-log action by {actor} ({len(actions)} of "
                f"{profile.nuke_actions} actions in 30 seconds).",
                actor_id=actor.id,
            )
            return

        cooldown_key = (guild.id, actor.id)
        if now < self.mitigation_cooldowns.get(cooldown_key, 0):
            return
        self.mitigation_cooldowns[cooldown_key] = now + 300
        member = guild.get_member(actor.id)
        if member is None:
            try:
                member = await guild.fetch_member(actor.id)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException) as exc:
                logging.error("Could not resolve anti-nuke actor %s: %s", actor.id, exc)

        action_result = "Automatic timeout was unavailable."
        if member is not None and can_bot_moderate(guild, member):
            bot_member = guild.me
            if bot_member and bot_member.guild_permissions.moderate_members:
                try:
                    await member.timeout(
                        timedelta(minutes=10),
                        reason=f"Orange Guard: {len(actions)} verified {kind} actions",
                    )
                    action_result = "Actor timed out for 10 minutes."
                except (discord.Forbidden, discord.HTTPException) as exc:
                    action_result = "Timeout failed; check the bot's permissions and role order."
                    logging.error("Anti-nuke timeout failed for %s: %s", actor.id, exc)

        await log_security_event(
            self.bot,
            guild,
            f"anti_nuke_{kind}",
            f"{len(actions)} verified {kind.replace('_', ' ')} actions by {actor} "
            f"within 30 seconds at {level.value} security. {action_result}",
            severity="HIGH",
            actor_id=actor.id,
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(AntiNuke(bot))