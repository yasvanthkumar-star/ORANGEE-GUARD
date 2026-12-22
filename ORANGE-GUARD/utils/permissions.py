import discord

from config import BOT_OWNER_IDS

REQUIRED_BOT_PERMISSIONS = (
    "view_channel",
    "send_messages",
    "embed_links",
    "view_audit_log",
    "manage_channels",
    "manage_messages",
    "read_message_history",
    "moderate_members",
    "kick_members",
    "ban_members",
)


def missing_bot_permissions(guild: discord.Guild) -> list[str]:
    bot_member = guild.me
    if bot_member is None:
        return list(REQUIRED_BOT_PERMISSIONS)
    return [
        permission
        for permission in REQUIRED_BOT_PERMISSIONS
        if not getattr(bot_member.guild_permissions, permission)
    ]


async def is_security_manager(interaction: discord.Interaction) -> bool:
    if interaction.guild is None:
        return False
    return (
        interaction.user.id in BOT_OWNER_IDS
        or interaction.user.id == interaction.guild.owner_id
    )


async def is_exempt(db, guild: discord.Guild, user: discord.abc.User) -> bool:
    return (
        user.id == guild.owner_id
        or user.id in BOT_OWNER_IDS
        or await db.is_trusted(guild.id, user.id)
    )


async def is_filter_exempt(db, guild: discord.Guild, user: discord.abc.User) -> bool:
    return await is_exempt(db, guild, user) or await db.is_whitelisted(guild.id, user.id)


def can_bot_moderate(guild: discord.Guild, target: discord.Member) -> bool:
    bot_member = guild.me
    if bot_member is None or target.id == guild.owner_id or target.id == bot_member.id:
        return False
    return target.top_role < bot_member.top_role