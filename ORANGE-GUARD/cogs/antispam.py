import logging
import time
from collections import defaultdict

import discord
from discord.ext import commands

from utils.logger import log_security_event
from utils.permissions import is_filter_exempt
from utils.security_config import get_security_profile
from utils.security_rules import SpamThresholds, add_message_sample, detect_spam


class AntiSpam(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.recent_messages = defaultdict(list)
        self.last_activity = {}
        self.next_cleanup = 0.0

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if message.guild is None or message.author.bot:
            return
        if not isinstance(message.author, discord.Member):
            return
        if await is_filter_exempt(self.bot.db, message.guild, message.author):
            return

        now = time.monotonic()
        key = (message.guild.id, message.author.id)
        recent = self.recent_messages[key]
        profile = await get_security_profile(self.bot.db, message.guild.id)
        thresholds = SpamThresholds(
            duplicate_messages=profile.duplicate_messages,
            mention_limit=profile.mention_limit,
            links_per_message=profile.links_per_message,
            link_messages=profile.link_messages,
        )
        mention_count = (
            len(message.mentions)
            + len(message.role_mentions)
            + (2 if message.mention_everyone else 0)
        )
        reason = detect_spam(message.content, mention_count, now, recent, thresholds)
        add_message_sample(recent, message.content, now)
        self.last_activity[key] = now
        self._cleanup(now)
        if reason is None:
            return

        try:
            await message.delete()
        except (discord.Forbidden, discord.HTTPException) as exc:
            logging.error("Could not remove spam message %s: %s", message.id, exc)
        await log_security_event(
            self.bot,
            message.guild,
            "anti_spam",
            f"Detected {reason} from {message.author} in #{message.channel}.",
            severity="MEDIUM",
            actor_id=message.author.id,
        )

    def _cleanup(self, now: float) -> None:
        if now < self.next_cleanup:
            return
        stale = [key for key, seen in self.last_activity.items() if now - seen > 600]
        for key in stale:
            self.last_activity.pop(key, None)
            self.recent_messages.pop(key, None)
        self.next_cleanup = now + 300


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(AntiSpam(bot))