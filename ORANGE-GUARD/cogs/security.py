import discord
from discord import app_commands
from discord.ext import commands

from config import SecurityLevel
from utils.lockdown import restore_guild_lockdown
from utils.logger import log_security_event
from utils.permissions import is_security_manager, missing_bot_permissions
from utils.security_config import get_security_level


class Security(commands.Cog):
    security = app_commands.Group(name="security", description="Configure server security.")
    trusted = app_commands.Group(
        name="trusted", description="Manage trusted administrators.", parent=security
    )
    whitelist = app_commands.Group(
        name="whitelist", description="Manage security exemptions.", parent=security
    )

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @security.command(name="status", description="Show security level and bot permissions.")
    @app_commands.guild_only()
    @app_commands.check(is_security_manager)
    async def status(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        if guild is None:
            return
        level = await get_security_level(self.bot.db, guild.id)
        channel_id = await self.bot.db.get_setting(guild.id, "log_channel_id")
        missing = missing_bot_permissions(guild)
        embed = discord.Embed(title="Orange Guard status", color=discord.Color.orange())
        embed.add_field(name="Security level", value=level.value.title(), inline=True)
        embed.add_field(
            name="Security event channel",
            value=f"<#{channel_id}>" if channel_id else "Not configured",
            inline=True,
        )
        embed.add_field(
            name="Bot permissions",
            value="All configured permissions are present."
            if not missing
            else "Missing: " + ", ".join(permission.replace("_", " ") for permission in missing),
            inline=False,
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @security.command(name="level", description="Set this server's security sensitivity.")
    @app_commands.guild_only()
    @app_commands.check(is_security_manager)
    @app_commands.choices(
        level=[
            app_commands.Choice(name=value.value.title(), value=value.value)
            for value in SecurityLevel
        ]
    )
    async def level(
        self, interaction: discord.Interaction, level: app_commands.Choice[str]
    ) -> None:
        if interaction.guild is None:
            return
        await self.bot.db.set_setting(interaction.guild.id, "security_level", level.value)
        await interaction.response.send_message(
            f"Security level set to **{level.name}**.", ephemeral=True
        )
        await log_security_event(
            self.bot,
            interaction.guild,
            "security_level_changed",
            f"{interaction.user} set the security level to {level.value}.",
            actor_id=interaction.user.id,
        )

    @security.command(name="log-channel", description="Set the security event log channel.")
    @app_commands.guild_only()
    @app_commands.check(is_security_manager)
    async def log_channel(
        self, interaction: discord.Interaction, channel: discord.TextChannel
    ) -> None:
        if interaction.guild is None or channel.guild.id != interaction.guild.id:
            return
        bot_member = interaction.guild.me
        if bot_member is None:
            await interaction.response.send_message(
                "The bot's server member data is unavailable; try again shortly.",
                ephemeral=True,
            )
            return
        permissions = channel.permissions_for(bot_member)
        if not permissions.send_messages or not permissions.embed_links:
            await interaction.response.send_message(
                "The bot needs Send Messages and Embed Links in that channel.", ephemeral=True
            )
            return
        await self.bot.db.set_setting(interaction.guild.id, "log_channel_id", str(channel.id))
        await interaction.response.send_message(
            f"Security events will be sent to {channel.mention}.", ephemeral=True
        )
        await log_security_event(
            self.bot,
            interaction.guild,
            "logging_configured",
            f"{interaction.user} configured {channel} as the security log channel.",
            actor_id=interaction.user.id,
        )

    @security.command(name="log-disable", description="Disable security event notifications.")
    @app_commands.guild_only()
    @app_commands.check(is_security_manager)
    async def log_disable(self, interaction: discord.Interaction) -> None:
        if interaction.guild is None:
            return
        await self.bot.db.set_setting(interaction.guild.id, "log_channel_id", "")
        await interaction.response.send_message(
            "Security event channel notifications are disabled; events remain in SQLite.",
            ephemeral=True,
        )

    @security.command(name="permissions", description="Check permissions required by enabled features.")
    @app_commands.guild_only()
    @app_commands.check(is_security_manager)
    async def permissions(self, interaction: discord.Interaction) -> None:
        if interaction.guild is None:
            return
        missing = missing_bot_permissions(interaction.guild)
        message = (
            "All configured bot permissions are present."
            if not missing
            else "Missing permissions: " + ", ".join(name.replace("_", " ") for name in missing)
        )
        await interaction.response.send_message(message, ephemeral=True)

    @security.command(
        name="restore-lockdown",
        description="Restore saved channel permissions after an automatic lockdown.",
    )
    @app_commands.guild_only()
    @app_commands.check(is_security_manager)
    @app_commands.checks.cooldown(1, 5.0)
    async def restore_lockdown(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        if guild is None:
            return
        restored, errors = await restore_guild_lockdown(guild, self.bot.db)
        response = f"Restored saved permissions in {restored} channel(s)."
        if errors:
            response += f" {len(errors)} channel(s) could not be restored; check bot logs."
        await interaction.response.send_message(response, ephemeral=True)
        await log_security_event(
            self.bot,
            guild,
            "lockdown_restored",
            f"{interaction.user} restored saved permissions in {restored} channel(s); "
            f"{len(errors)} channel(s) failed.",
            severity="HIGH" if errors else "INFO",
            actor_id=interaction.user.id,
        )

    @security.command(name="events", description="Show recent security events.")
    @app_commands.guild_only()
    @app_commands.check(is_security_manager)
    async def events(self, interaction: discord.Interaction) -> None:
        if interaction.guild is None:
            return
        rows = await self.bot.db.get_security_events(interaction.guild.id, limit=10)
        embed = discord.Embed(title="Recent security events", color=discord.Color.orange())
        if not rows:
            embed.description = "No security events have been recorded."
        else:
            embed.description = "\n".join(
                f"**{row['event_type']}** ({row['severity']}) — {row['details'][:180]} "
                f"`{row['created_at'][:19]} UTC`"
                for row in rows
            )[:4000]
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @trusted.command(name="add", description="Trust an administrator for automated protections.")
    @app_commands.guild_only()
    @app_commands.check(is_security_manager)
    async def trusted_add(
        self, interaction: discord.Interaction, member: discord.Member
    ) -> None:
        if interaction.guild is None:
            return
        await self.bot.db.add_trusted_user(
            interaction.guild.id, member.id, interaction.user.id
        )
        await interaction.response.send_message(
            f"{member.mention} is now trusted and exempt from automated protections.",
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )
        await log_security_event(
            self.bot, interaction.guild, "trusted_user_added",
            f"{interaction.user} trusted member {member} ({member.id}).",
            actor_id=interaction.user.id,
        )

    @trusted.command(name="remove", description="Remove an administrator from the trusted list.")
    @app_commands.guild_only()
    @app_commands.check(is_security_manager)
    async def trusted_remove(
        self, interaction: discord.Interaction, member: discord.Member
    ) -> None:
        if interaction.guild is None:
            return
        removed = await self.bot.db.remove_trusted_user(interaction.guild.id, member.id)
        await interaction.response.send_message(
            "Trusted entry removed." if removed else "That member was not trusted.",
            ephemeral=True,
        )
        if removed:
            await log_security_event(
                self.bot, interaction.guild, "trusted_user_removed",
                f"{interaction.user} removed trusted member {member} ({member.id}).",
                actor_id=interaction.user.id,
            )

    @trusted.command(name="list", description="List trusted administrators.")
    @app_commands.guild_only()
    @app_commands.check(is_security_manager)
    async def trusted_list(self, interaction: discord.Interaction) -> None:
        if interaction.guild is None:
            return
        user_ids = await self.bot.db.list_trusted_users(interaction.guild.id)
        response = ", ".join(f"<@{user_id}>" for user_id in user_ids) or "No trusted users."
        await interaction.response.send_message(
            response, ephemeral=True, allowed_mentions=discord.AllowedMentions.none()
        )

    @whitelist.command(name="add", description="Exempt a member from spam and raid filtering.")
    @app_commands.guild_only()
    @app_commands.check(is_security_manager)
    async def whitelist_add(
        self, interaction: discord.Interaction, member: discord.Member
    ) -> None:
        if interaction.guild is None:
            return
        await self.bot.db.add_whitelisted_user(
            interaction.guild.id, member.id, interaction.user.id
        )
        await interaction.response.send_message(
            f"{member.mention} is now exempt from automated spam and raid filtering.",
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )
        await log_security_event(
            self.bot, interaction.guild, "whitelist_user_added",
            f"{interaction.user} added {member} ({member.id}) to the whitelist.",
            actor_id=interaction.user.id,
        )

    @whitelist.command(name="remove", description="Remove a member from the security whitelist.")
    @app_commands.guild_only()
    @app_commands.check(is_security_manager)
    async def whitelist_remove(
        self, interaction: discord.Interaction, member: discord.Member
    ) -> None:
        if interaction.guild is None:
            return
        removed = await self.bot.db.remove_whitelisted_user(interaction.guild.id, member.id)
        await interaction.response.send_message(
            "Whitelist entry removed." if removed else "That member was not whitelisted.",
            ephemeral=True,
        )
        if removed:
            await log_security_event(
                self.bot, interaction.guild, "whitelist_user_removed",
                f"{interaction.user} removed {member} ({member.id}) from the whitelist.",
                actor_id=interaction.user.id,
            )

    @whitelist.command(name="list", description="List members exempt from spam and raid filtering.")
    @app_commands.guild_only()
    @app_commands.check(is_security_manager)
    async def whitelist_list(self, interaction: discord.Interaction) -> None:
        if interaction.guild is None:
            return
        user_ids = await self.bot.db.list_whitelisted_users(interaction.guild.id)
        response = ", ".join(f"<@{user_id}>" for user_id in user_ids) or "No whitelisted users."
        await interaction.response.send_message(
            response, ephemeral=True, allowed_mentions=discord.AllowedMentions.none()
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Security(bot))