from datetime import timedelta

import discord
from discord import app_commands
from discord.ext import commands

from utils.lockdown import lock_channel, restore_channel
from utils.logger import log_security_event
from utils.permissions import can_bot_moderate


def _hierarchy_error(
    interaction: discord.Interaction,
    target: discord.Member,
    require_bot_hierarchy: bool = True,
) -> str | None:
    guild = interaction.guild
    moderator = interaction.user
    if guild is None or not isinstance(moderator, discord.Member):
        return "This command can only be used by a server member."
    if target.id == moderator.id:
        return "You cannot target yourself."
    if target.id == guild.owner_id:
        return "The server owner cannot be targeted."
    if moderator.id != guild.owner_id and not target.top_role < moderator.top_role:
        return "The target must have a lower role than you."
    if require_bot_hierarchy and not can_bot_moderate(guild, target):
        return "The bot must have a role above the target to moderate them."
    return None


def _has_guild_permission(guild: discord.Guild, permission: str) -> bool:
    bot_member = guild.me
    return bot_member is not None and getattr(bot_member.guild_permissions, permission)


def _channel_permission_error(
    interaction: discord.Interaction,
    channel: discord.TextChannel,
    permission: str,
) -> str | None:
    guild = interaction.guild
    moderator = interaction.user
    if guild is None or channel.guild.id != guild.id:
        return "Choose a text channel in this server."
    if not isinstance(moderator, discord.Member) or not getattr(
        channel.permissions_for(moderator), permission
    ):
        return f"You need the {permission.replace('_', ' ').title()} permission in {channel.mention}."
    bot_member = guild.me
    if bot_member is None or not getattr(channel.permissions_for(bot_member), permission):
        return f"The bot needs the {permission.replace('_', ' ').title()} permission in {channel.mention}."
    return None


def _valid_reason(reason: str | None) -> str:
    value = (reason or "").strip() or "No reason provided"
    if len(value) > 500:
        raise ValueError("Reason must be 500 characters or fewer.")
    return value


def _moderation_embed(
    title: str, member: discord.Member, moderator: discord.abc.User, reason: str
) -> discord.Embed:
    embed = discord.Embed(title=title, color=discord.Color.orange())
    embed.add_field(name="User", value=f"{member.mention} (`{member.id}`)", inline=False)
    embed.add_field(name="Moderator", value=moderator.mention, inline=True)
    embed.add_field(name="Reason", value=reason[:1024], inline=False)
    return embed


class Moderation(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(name="ban", description="Ban a member from this server.")
    @app_commands.guild_only()
    @app_commands.checks.has_permissions(ban_members=True)
    @app_commands.checks.cooldown(1, 3.0)
    async def ban(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        reason: str | None = None,
    ) -> None:
        guild = interaction.guild
        if guild is None:
            return
        hierarchy_error = _hierarchy_error(interaction, member)
        if hierarchy_error:
            await interaction.response.send_message(hierarchy_error, ephemeral=True)
            return
        try:
            reason_value = _valid_reason(reason)
        except ValueError as exc:
            await interaction.response.send_message(str(exc), ephemeral=True)
            return
        if not _has_guild_permission(guild, "ban_members"):
            await interaction.response.send_message(
                "The bot is missing the Ban Members permission.", ephemeral=True
            )
            return
        await member.ban(reason=f"{interaction.user}: {reason_value}", delete_message_seconds=0)
        await interaction.response.send_message(
            embed=_moderation_embed("Member banned", member, interaction.user, reason_value),
            allowed_mentions=discord.AllowedMentions.none(),
        )
        await log_security_event(
            self.bot, guild, "moderation_ban", f"Banned member `{member.id}`.",
            actor_id=interaction.user.id,
        )

    @app_commands.command(name="kick", description="Kick a member from this server.")
    @app_commands.guild_only()
    @app_commands.checks.has_permissions(kick_members=True)
    @app_commands.checks.cooldown(1, 3.0)
    async def kick(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        reason: str | None = None,
    ) -> None:
        guild = interaction.guild
        if guild is None:
            return
        hierarchy_error = _hierarchy_error(interaction, member)
        if hierarchy_error:
            await interaction.response.send_message(hierarchy_error, ephemeral=True)
            return
        try:
            reason_value = _valid_reason(reason)
        except ValueError as exc:
            await interaction.response.send_message(str(exc), ephemeral=True)
            return
        if not _has_guild_permission(guild, "kick_members"):
            await interaction.response.send_message(
                "The bot is missing the Kick Members permission.", ephemeral=True
            )
            return
        await member.kick(reason=f"{interaction.user}: {reason_value}")
        await interaction.response.send_message(
            embed=_moderation_embed("Member kicked", member, interaction.user, reason_value),
            allowed_mentions=discord.AllowedMentions.none(),
        )
        await log_security_event(
            self.bot, guild, "moderation_kick", f"Kicked member `{member.id}`.",
            actor_id=interaction.user.id,
        )

    @app_commands.command(name="timeout", description="Timeout a member for up to 28 days.")
    @app_commands.guild_only()
    @app_commands.checks.has_permissions(moderate_members=True)
    @app_commands.checks.cooldown(1, 3.0)
    async def timeout(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        minutes: app_commands.Range[int, 1, 40320],
        reason: str | None = None,
    ) -> None:
        guild = interaction.guild
        if guild is None:
            return
        hierarchy_error = _hierarchy_error(interaction, member)
        if hierarchy_error:
            await interaction.response.send_message(hierarchy_error, ephemeral=True)
            return
        try:
            reason_value = _valid_reason(reason)
        except ValueError as exc:
            await interaction.response.send_message(str(exc), ephemeral=True)
            return
        if not _has_guild_permission(guild, "moderate_members"):
            await interaction.response.send_message(
                "The bot is missing the Moderate Members permission.", ephemeral=True
            )
            return
        await member.timeout(
            timedelta(minutes=minutes), reason=f"{interaction.user}: {reason_value}"
        )
        await interaction.response.send_message(
            embed=_moderation_embed(
                f"Member timed out for {minutes} minute(s)", member, interaction.user, reason_value
            ),
            allowed_mentions=discord.AllowedMentions.none(),
        )
        await log_security_event(
            self.bot, guild, "moderation_timeout",
            f"Timed out member `{member.id}` for {minutes} minute(s).",
            actor_id=interaction.user.id,
        )

    @app_commands.command(name="untimeout", description="Remove a member's active timeout.")
    @app_commands.guild_only()
    @app_commands.checks.has_permissions(moderate_members=True)
    @app_commands.checks.cooldown(1, 3.0)
    async def untimeout(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        reason: str | None = None,
    ) -> None:
        guild = interaction.guild
        if guild is None:
            return
        hierarchy_error = _hierarchy_error(interaction, member)
        if hierarchy_error:
            await interaction.response.send_message(hierarchy_error, ephemeral=True)
            return
        if not _has_guild_permission(guild, "moderate_members"):
            await interaction.response.send_message(
                "The bot is missing the Moderate Members permission.", ephemeral=True
            )
            return
        timed_out_until = member.timed_out_until
        if timed_out_until is None or timed_out_until <= discord.utils.utcnow():
            await interaction.response.send_message(
                "That member does not have an active timeout.", ephemeral=True
            )
            return
        try:
            reason_value = _valid_reason(reason)
        except ValueError as exc:
            await interaction.response.send_message(str(exc), ephemeral=True)
            return
        await member.timeout(None, reason=f"{interaction.user}: {reason_value}")
        await interaction.response.send_message(
            embed=_moderation_embed(
                "Member timeout removed", member, interaction.user, reason_value
            ),
            allowed_mentions=discord.AllowedMentions.none(),
        )
        await log_security_event(
            self.bot,
            guild,
            "moderation_untimeout",
            f"Removed timeout for member `{member.id}`.",
            actor_id=interaction.user.id,
        )

    @app_commands.command(name="warn", description="Record a warning for a member.")
    @app_commands.guild_only()
    @app_commands.checks.has_permissions(manage_messages=True)
    @app_commands.checks.cooldown(1, 3.0)
    async def warn(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        reason: str,
    ) -> None:
        guild = interaction.guild
        if guild is None:
            return
        hierarchy_error = _hierarchy_error(
            interaction, member, require_bot_hierarchy=False
        )
        if hierarchy_error:
            await interaction.response.send_message(hierarchy_error, ephemeral=True)
            return
        try:
            reason_value = _valid_reason(reason)
        except ValueError as exc:
            await interaction.response.send_message(str(exc), ephemeral=True)
            return
        warning_id = await self.bot.db.add_warning(
            guild.id,
            member.id,
            interaction.user.id,
            reason_value,
            discord.utils.utcnow().isoformat(),
        )
        await interaction.response.send_message(
            embed=_moderation_embed(f"Warning recorded (#{warning_id})", member, interaction.user, reason_value),
            allowed_mentions=discord.AllowedMentions.none(),
        )
        await log_security_event(
            self.bot, guild, "moderation_warning",
            f"Warning #{warning_id} issued to member `{member.id}`.",
            actor_id=interaction.user.id,
        )

    @app_commands.command(name="warnings", description="Show recent recorded warnings for a member.")
    @app_commands.guild_only()
    @app_commands.checks.has_permissions(manage_messages=True)
    async def warnings(
        self, interaction: discord.Interaction, member: discord.Member
    ) -> None:
        if interaction.guild is None:
            return
        rows = await self.bot.db.get_warnings(interaction.guild.id, member.id, limit=10)
        embed = discord.Embed(
            title=f"Recent warnings for {member}",
            color=discord.Color.orange(),
        )
        if not rows:
            embed.description = "No warnings are recorded."
        else:
            embed.description = "\n".join(
                f"**#{row['id']}** — {row['reason'][:300]} "
                f"(by <@{row['moderator_id']}>; {row['created_at'][:19]} UTC)"
                for row in rows
            )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="clear", description="Delete 1–100 recent messages.")
    @app_commands.guild_only()
    @app_commands.checks.has_permissions(manage_messages=True)
    @app_commands.checks.cooldown(1, 5.0)
    async def clear(
        self,
        interaction: discord.Interaction,
        amount: app_commands.Range[int, 1, 100],
        channel: discord.TextChannel | None = None,
    ) -> None:
        if interaction.guild is None:
            return
        target_channel = channel or interaction.channel
        if not isinstance(target_channel, discord.TextChannel):
            await interaction.response.send_message(
                "Choose a standard text channel.", ephemeral=True
            )
            return
        if target_channel.guild.id != interaction.guild.id:
            await interaction.response.send_message(
                "Choose a text channel in this server.", ephemeral=True
            )
            return
        actor = interaction.user
        bot_member = interaction.guild.me
        actor_permissions = (
            target_channel.permissions_for(actor)
            if isinstance(actor, discord.Member)
            else discord.Permissions.none()
        )
        bot_permissions = (
            target_channel.permissions_for(bot_member)
            if bot_member is not None
            else discord.Permissions.none()
        )
        if (
            not actor_permissions.view_channel
            or not actor_permissions.manage_messages
        ):
            await interaction.response.send_message(
                f"You need View Channel and Manage Messages in {target_channel.mention}.",
                ephemeral=True,
            )
            return
        if (
            not bot_permissions.view_channel
            or not bot_permissions.manage_messages
            or not bot_permissions.read_message_history
        ):
            await interaction.response.send_message(
                f"The bot needs View Channel, Manage Messages, and Read Message History in "
                f"{target_channel.mention}.",
                ephemeral=True,
            )
            return
        await interaction.response.defer(ephemeral=True)
        deleted = await target_channel.purge(limit=amount)
        await interaction.followup.send(
            f"Deleted {len(deleted)} message(s) in {target_channel.mention}.", ephemeral=True
        )
        if interaction.guild:
            await log_security_event(
                self.bot,
                interaction.guild,
                "moderation_clear",
                f"{interaction.user} deleted {len(deleted)} messages in #{target_channel}.",
                actor_id=interaction.user.id,
            )

    @app_commands.command(name="lock", description="Lock a text channel for @everyone.")
    @app_commands.guild_only()
    @app_commands.checks.has_permissions(manage_channels=True)
    @app_commands.checks.cooldown(1, 3.0)
    async def lock(
        self,
        interaction: discord.Interaction,
        channel: discord.TextChannel | None = None,
    ) -> None:
        target = channel or interaction.channel
        if not isinstance(target, discord.TextChannel):
            await interaction.response.send_message(
                "Choose a standard text channel.", ephemeral=True
            )
            return
        permission_error = _channel_permission_error(
            interaction, target, "manage_channels"
        )
        if permission_error:
            await interaction.response.send_message(permission_error, ephemeral=True)
            return
        await lock_channel(target, self.bot.db, f"Locked by {interaction.user}")
        await interaction.response.send_message(f"Locked {target.mention}.", ephemeral=True)
        await log_security_event(
            self.bot,
            target.guild,
            "moderation_lock",
            f"{interaction.user} locked #{target}.",
            actor_id=interaction.user.id,
        )

    @app_commands.command(name="unlock", description="Restore a text channel's saved permissions.")
    @app_commands.guild_only()
    @app_commands.checks.has_permissions(manage_channels=True)
    @app_commands.checks.cooldown(1, 3.0)
    async def unlock(
        self,
        interaction: discord.Interaction,
        channel: discord.TextChannel | None = None,
    ) -> None:
        target = channel or interaction.channel
        if not isinstance(target, discord.TextChannel):
            await interaction.response.send_message(
                "Choose a standard text channel.", ephemeral=True
            )
            return
        permission_error = _channel_permission_error(
            interaction, target, "manage_channels"
        )
        if permission_error:
            await interaction.response.send_message(permission_error, ephemeral=True)
            return
        await restore_channel(target, self.bot.db, reason=f"Unlocked by {interaction.user}")
        await interaction.response.send_message(
            f"Restored the saved @everyone send permission for {target.mention}.",
            ephemeral=True,
        )
        await log_security_event(
            self.bot,
            target.guild,
            "moderation_unlock",
            f"{interaction.user} unlocked #{target}.",
            actor_id=interaction.user.id,
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Moderation(bot))