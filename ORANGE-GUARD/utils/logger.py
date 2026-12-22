import logging
import os
import re
from datetime import datetime, timezone

import discord

LOG_CATEGORIES = ("member", "message", "role", "channel", "moderation")
_AUTHORIZATION_VALUE = re.compile(
    r"""(?ix)\b(?:proxy-authorization|authorization)\b\s*[:=]\s*
    (?:bearer\s+)?(?:"[^"]*"|'[^']*'|[^\s,;]+)"""
)
_SECRET_ASSIGNMENT = re.compile(
    r"""(?ix)
    \b(password|passwd|passphrase|token|access[_-]?token|secret|client[_-]?secret|
       api[_-]?key|private[_-]?key)\b
    \s*[:=]\s*(?:"[^"]*"|'[^']*'|[^\s,;]+)
    """
)
_DISCORD_TOKEN = re.compile(r"(?<![\w-])[\w-]{24,}\.[\w-]{6}\.[\w-]{25,}(?![\w-])")


def configure_logging() -> None:
    level_name = os.getenv("LOG_LEVEL", "INFO").upper()
    level = getattr(logging, level_name, None)
    if not isinstance(level, int):
        raise ValueError(f"LOG_LEVEL is not a valid logging level: {level_name}")
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def redact_sensitive_details(details: str) -> str:
    details = _AUTHORIZATION_VALUE.sub("[REDACTED]", details)
    details = _SECRET_ASSIGNMENT.sub("[REDACTED]", details)
    return _DISCORD_TOKEN.sub("[REDACTED]", details)


def _event_category(event_type: str) -> str | None:
    if event_type in {"member_banned", "member_unbanned"}:
        return "member"
    if event_type.startswith("anti_nuke_"):
        return "moderation"
    for category in ("member", "message", "role", "channel", "moderation"):
        if event_type.startswith(f"{category}_"):
            return category
    return None


async def log_security_event(
    bot,
    guild: discord.Guild,
    event_type: str,
    details: str,
    severity: str = "INFO",
    actor_id: int | None = None,
    category: str | None = None,
) -> None:
    selected_category = category or _event_category(event_type)
    if selected_category is not None and selected_category not in LOG_CATEGORIES:
        raise ValueError(f"Unknown log category: {selected_category}")
    created_at = datetime.now(timezone.utc).isoformat()
    safe_details = redact_sensitive_details(details)
    await bot.db.record_security_event(
        guild.id, event_type, severity, actor_id, safe_details, created_at
    )
    channel_value = None
    if selected_category is not None:
        category_channel = await bot.db.get_setting(
            guild.id, f"logging_{selected_category}_channel_id"
        )
        if category_channel == "disabled":
            return
        if category_channel:
            channel_value = category_channel
    if not channel_value:
        channel_value = await bot.db.get_setting(guild.id, "log_channel_id")
    if not channel_value:
        return
    try:
        channel_id = int(channel_value)
    except ValueError:
        logging.error("Invalid log channel ID saved for guild %s", guild.id)
        return
    channel = guild.get_channel(channel_id)
    if not isinstance(channel, (discord.TextChannel, discord.Thread)):
        logging.warning("Configured log channel %s is unavailable in guild %s", channel_id, guild.id)
        return

    color = discord.Color.red() if severity == "HIGH" else discord.Color.orange()
    embed = discord.Embed(
        title=f"Security event: {event_type.replace('_', ' ').title()}",
        description=safe_details[:4000],
        color=color,
        timestamp=datetime.now(timezone.utc),
    )
    if actor_id is not None:
        embed.add_field(name="Actor", value=f"`{actor_id}`", inline=True)
    try:
        await channel.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())
    except (discord.Forbidden, discord.HTTPException) as exc:
        logging.error("Could not send security event to channel %s: %s", channel_id, exc)