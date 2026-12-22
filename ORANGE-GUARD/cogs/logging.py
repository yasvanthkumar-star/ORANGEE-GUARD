import discord
from discord.ext import commands

from utils.logger import log_security_event


class SecurityLogging(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @commands.Cog.listener()
    async def on_guild_channel_create(self, channel: discord.abc.GuildChannel) -> None:
        await log_security_event(
            self.bot,
            channel.guild,
            "channel_created",
            f"Channel created: {channel.name} (`{channel.id}`).",
        )

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel: discord.abc.GuildChannel) -> None:
        await log_security_event(
            self.bot,
            channel.guild,
            "channel_deleted",
            f"Channel deleted: {channel.name} (`{channel.id}`).",
            severity="MEDIUM",
        )

    @commands.Cog.listener()
    async def on_guild_role_create(self, role: discord.Role) -> None:
        await log_security_event(
            self.bot,
            role.guild,
            "role_created",
            f"Role created: {role.name} (`{role.id}`).",
        )

    @commands.Cog.listener()
    async def on_guild_role_delete(self, role: discord.Role) -> None:
        await log_security_event(
            self.bot,
            role.guild,
            "role_deleted",
            f"Role deleted: {role.name} (`{role.id}`).",
            severity="MEDIUM",
        )

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        await log_security_event(
            self.bot,
            member.guild,
            "member_joined",
            f"Member joined: {member} (`{member.id}`).",
        )

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member) -> None:
        await log_security_event(
            self.bot,
            member.guild,
            "member_left",
            f"Member left or was removed: {member} (`{member.id}`).",
            severity="MEDIUM",
        )

    @commands.Cog.listener()
    async def on_member_ban(self, guild: discord.Guild, user: discord.User) -> None:
        await log_security_event(
            self.bot,
            guild,
            "member_banned",
            f"Member banned: {user} (`{user.id}`).",
            severity="MEDIUM",
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(SecurityLogging(bot))
import discord
from discord import app_commands
from discord.ext import commands

from utils.logger import LOG_CATEGORIES, log_security_event


CATEGORY_CHOICES = [
    app_commands.Choice(name=category.title(), value=category)
    for category in LOG_CATEGORIES
]


class SecurityLogging(commands.Cog):
    logging_group = app_commands.Group(
        name="logging",
        description="Configure member, message, role, channel, and moderation logs.",
    )

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @logging_group.command(name="set-channel", description="Set a channel for one event category.")
    @app_commands.guild_only()
    @app_commands.checks.has_permissions(manage_guild=True)
    @app_commands.checks.cooldown(1, 5.0)
    @app_commands.choices(category=CATEGORY_CHOICES)
    async def set_channel(
        self,
        interaction: discord.Interaction,
        category: app_commands.Choice[str],
        channel: discord.TextChannel,
    ) -> None:
        guild = interaction.guild
        if guild is None or channel.guild.id != guild.id:
            await interaction.response.send_message(
                "Choose a text channel in this server.", ephemeral=True
            )
            return
        bot_member = guild.me
        if bot_member is None:
            await interaction.response.send_message(
                "The bot's server member data is unavailable; try again shortly.",
                ephemeral=True,
            )
            return
        permissions = channel.permissions_for(bot_member)
        if not permissions.view_channel or not permissions.send_messages or not permissions.embed_links:
            await interaction.response.send_message(
                "The bot needs View Channel, Send Messages, and Embed Links in that channel.",
                ephemeral=True,
            )
            return

        await self.bot.db.set_setting(
            guild.id,
            f"logging_{category.value}_channel_id",
            str(channel.id),
        )
        await interaction.response.send_message(
            f"{category.name} logs will be sent to {channel.mention}.",
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )
        await log_security_event(
            self.bot,
            guild,
            "logging_channel_configured",
            f"User {interaction.user.id} configured the {category.value} log channel "
            f"(`{channel.id}`).",
            actor_id=interaction.user.id,
        )

    @logging_group.command(name="disable", description="Disable notifications for one event category.")
    @app_commands.guild_only()
    @app_commands.checks.has_permissions(manage_guild=True)
    @app_commands.checks.cooldown(1, 5.0)
    @app_commands.choices(category=CATEGORY_CHOICES)
    async def disable(
        self,
        interaction: discord.Interaction,
        category: app_commands.Choice[str],
    ) -> None:
        if interaction.guild is None:
            return
        await self.bot.db.set_setting(
            interaction.guild.id,
            f"logging_{category.value}_channel_id",
            "disabled",
        )
        await interaction.response.send_message(
            f"{category.name} event notifications are disabled. Events are still stored in SQLite.",
            ephemeral=True,
        )
        await log_security_event(
            self.bot,
            interaction.guild,
            "logging_category_disabled",
            f"User {interaction.user.id} disabled {category.value} event notifications.",
            actor_id=interaction.user.id,
        )

    @logging_group.command(name="reset", description="Use the shared security log channel for a category.")
    @app_commands.guild_only()
    @app_commands.checks.has_permissions(manage_guild=True)
    @app_commands.checks.cooldown(1, 5.0)
    @app_commands.choices(category=CATEGORY_CHOICES)
    async def reset(
        self,
        interaction: discord.Interaction,
        category: app_commands.Choice[str],
    ) -> None:
        if interaction.guild is None:
            return
        await self.bot.db.set_setting(
            interaction.guild.id,
            f"logging_{category.value}_channel_id",
            "",
        )
        await interaction.response.send_message(
            f"{category.name} logs now use the shared security channel, if configured.",
            ephemeral=True,
        )
        await log_security_event(
            self.bot,
            interaction.guild,
            "logging_channel_reset",
            f"User {interaction.user.id} reset the {category.value} log destination.",
            actor_id=interaction.user.id,
        )

    @logging_group.command(name="status", description="Show configured event log channels.")
    @app_commands.guild_only()
    @app_commands.checks.has_permissions(manage_guild=True)
    async def status(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        if guild is None:
            return
        shared_channel = await self.bot.db.get_setting(guild.id, "log_channel_id")
        embed = discord.Embed(title="Event logging configuration", color=discord.Color.orange())
        embed.add_field(
            name="Shared security channel",
            value=f"<#{shared_channel}>" if shared_channel else "Not configured",
            inline=False,
        )
        for category in LOG_CATEGORIES:
            channel_value = await self.bot.db.get_setting(
                guild.id, f"logging_{category}_channel_id"
            )
            if channel_value == "disabled":
                destination = "Disabled (events remain in SQLite)"
            elif channel_value:
                destination = f"<#{channel_value}>"
            elif shared_channel:
                destination = f"Shared channel <#{shared_channel}>"
            else:
                destination = "SQLite only (no notification channel)"
            embed.add_field(name=category.title(), value=destination, inline=True)
        await interaction.response.send_message(
            embed=embed,
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @commands.Cog.listener()
    async def on_guild_channel_create(self, channel: discord.abc.GuildChannel) -> None:
        await log_security_event(
            self.bot,
            channel.guild,
            "channel_created",
            f"Channel created: `{channel.id}`.",
        )

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel: discord.abc.GuildChannel) -> None:
        await log_security_event(
            self.bot,
            channel.guild,
            "channel_deleted",
            f"Channel deleted: `{channel.id}`.",
            severity="MEDIUM",
        )

    @commands.Cog.listener()
    async def on_guild_channel_update(
        self,
        before: discord.abc.GuildChannel,
        after: discord.abc.GuildChannel,
    ) -> None:
        changes = []
        if before.name != after.name:
            changes.append("name")
        if before.overwrites != after.overwrites:
            changes.append("permission overwrites")
        if not changes:
            changes.append("settings")
        await log_security_event(
            self.bot,
            after.guild,
            "channel_updated",
            f"Channel `{after.id}` updated: {', '.join(changes)}.",
        )

    @commands.Cog.listener()
    async def on_guild_role_create(self, role: discord.Role) -> None:
        await log_security_event(
            self.bot,
            role.guild,
            "role_created",
            f"Role created: `{role.id}`.",
        )

    @commands.Cog.listener()
    async def on_guild_role_delete(self, role: discord.Role) -> None:
        await log_security_event(
            self.bot,
            role.guild,
            "role_deleted",
            f"Role deleted: `{role.id}`.",
            severity="MEDIUM",
        )

    @commands.Cog.listener()
    async def on_guild_role_update(self, before: discord.Role, after: discord.Role) -> None:
        changes = []
        if before.name != after.name:
            changes.append("name")
        if before.permissions != after.permissions:
            changes.append("permissions")
        if not changes:
            changes.append("settings")
        if before.permissions.administrator != after.permissions.administrator:
            changes.append(
                "Administrator permission granted"
                if after.permissions.administrator
                else "Administrator permission removed"
            )
        await log_security_event(
            self.bot,
            after.guild,
            "role_updated",
            f"Role `{after.id}` updated: {', '.join(changes)}.",
            severity="HIGH" if after.permissions.administrator and not before.permissions.administrator else "INFO",
        )

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        await log_security_event(
            self.bot,
            member.guild,
            "member_joined",
            f"Member joined: `{member.id}`.",
        )

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member) -> None:
        await log_security_event(
            self.bot,
            member.guild,
            "member_left",
            f"Member left or was removed: `{member.id}`.",
            severity="MEDIUM",
        )

    @commands.Cog.listener()
    async def on_member_update(
        self,
        before: discord.Member,
        after: discord.Member,
    ) -> None:
        if before.nick != after.nick:
            await log_security_event(
                self.bot,
                after.guild,
                "member_nickname_changed",
                f"Member {after.id} changed nickname.",
            )

        before_roles = {role.id for role in before.roles if role.id != before.guild.id}
        after_roles = {role.id for role in after.roles if role.id != after.guild.id}
        added = sorted(after_roles - before_roles)
        removed = sorted(before_roles - after_roles)
        if added or removed:
            await log_security_event(
                self.bot,
                after.guild,
                "member_roles_changed",
                f"Member {after.id} role IDs added: {added[:20]}; removed: {removed[:20]}.",
            )

    @commands.Cog.listener()
    async def on_member_ban(self, guild: discord.Guild, user: discord.User) -> None:
        await log_security_event(
            self.bot,
            guild,
            "member_banned",
            f"Member banned: `{user.id}`.",
            severity="MEDIUM",
        )

    @commands.Cog.listener()
    async def on_member_unban(self, guild: discord.Guild, user: discord.User) -> None:
        await log_security_event(
            self.bot,
            guild,
            "member_unbanned",
            f"Member unbanned: `{user.id}`.",
            severity="MEDIUM",
        )

    @commands.Cog.listener()
    async def on_audit_log_entry_create(self, entry: discord.AuditLogEntry) -> None:
        guild = entry.guild
        actor_id = entry.user_id
        if self.bot.user is not None and actor_id == self.bot.user.id:
            return

        action_names = {
            discord.AuditLogAction.kick: "moderation_kick",
            discord.AuditLogAction.ban: "moderation_ban",
            discord.AuditLogAction.unban: "moderation_unban",
        }
        event_type = action_names.get(entry.action)
        if entry.action is discord.AuditLogAction.member_update:
            before_timeout = getattr(entry.before, "timed_out_until", None)
            after_timeout = getattr(entry.after, "timed_out_until", None)
            if before_timeout == after_timeout:
                return
            active_timeout = (
                after_timeout is not None and after_timeout > discord.utils.utcnow()
            )
            event_type = (
                "moderation_timeout_set"
                if active_timeout
                else "moderation_timeout_removed"
            )
        if event_type is None:
            return

        target_id = getattr(entry.target, "id", None)
        target_description = (
            f"target `{target_id}`" if target_id is not None else "unknown target"
        )
        actor_description = (
            f"actor `{actor_id}`" if actor_id is not None else "unknown actor"
        )
        await log_security_event(
            self.bot,
            guild,
            event_type,
            f"Audit log recorded {event_type.removeprefix('moderation_')} "
            f"for {target_description} by {actor_description}.",
            severity="MEDIUM",
            actor_id=actor_id,
            category="moderation",
        )

    @commands.Cog.listener()
    async def on_message_edit(
        self,
        before: discord.Message,
        after: discord.Message,
    ) -> None:
        if before.guild is None or before.author.bot:
            return
        if before.content == after.content and len(before.attachments) == len(after.attachments):
            return
        await log_security_event(
            self.bot,
            before.guild,
            "message_edited",
            f"Message `{before.id}` by user `{before.author.id}` was edited in "
            f"channel `{before.channel.id}`. Message content and attachment names are not logged.",
        )

    @commands.Cog.listener()
    async def on_message_delete(self, message: discord.Message) -> None:
        if message.guild is None or message.author.bot:
            return
        await log_security_event(
            self.bot,
            message.guild,
            "message_deleted",
            f"Message `{message.id}` by user `{message.author.id}` was deleted in "
            f"channel `{message.channel.id}`. Message content and attachment names are not logged.",
        )

    @commands.Cog.listener()
    async def on_bulk_message_delete(self, messages: list[discord.Message]) -> None:
        if not messages or messages[0].guild is None:
            return
        guild = messages[0].guild
        channel_id = messages[0].channel.id
        await log_security_event(
            self.bot,
            guild,
            "message_bulk_deleted",
            f"{len(messages)} messages were bulk-deleted in channel `{channel_id}`. "
            "Message content and attachment names are not logged.",
            severity="MEDIUM",
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(SecurityLogging(bot))