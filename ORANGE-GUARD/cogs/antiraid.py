import logging
import time
from collections import defaultdict, deque

import discord
from discord.ext import commands

from config import SecurityLevel
from utils.lockdown import apply_guild_lockdown
from utils.logger import log_security_event
from utils.permissions import is_filter_exempt
from utils.security_config import get_security_level, get_security_profile


class AntiRaid(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.joins = defaultdict(deque)
        self.lockdown_cooldowns = {}

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        if await is_filter_exempt(self.bot.db, member.guild, member):
            return

        now = time.monotonic()
        joins = self.joins[member.guild.id]
        joins.append(now)
        while joins and now - joins[0] > 10:
            joins.popleft()

        profile = await get_security_profile(self.bot.db, member.guild.id)
        if len(joins) < profile.raid_joins:
            return
        if now < self.lockdown_cooldowns.get(member.guild.id, 0):
            return

        self.lockdown_cooldowns[member.guild.id] = now + 600
        locked, errors = await apply_guild_lockdown(member.guild, self.bot.db)
        security_level = await get_security_level(self.bot.db, member.guild.id)
        detail = (
            f"{len(joins)} members joined within 10 seconds at {security_level.value} security. "
            f"Automatic lockdown attempted on {locked} text channels."
        )
        if errors:
            detail += f" {len(errors)} channel(s) could not be locked."
        await log_security_event(
            self.bot,
            member.guild,
            "anti_raid_lockdown",
            detail,
            severity="HIGH",
        )
        logging.warning("Anti-raid lockdown triggered in guild %s", member.guild.id)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(AntiRaid(bot))