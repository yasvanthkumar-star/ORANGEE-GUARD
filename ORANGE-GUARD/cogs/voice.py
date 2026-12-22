import discord
from discord import app_commands
from discord.ext import commands


class Voice(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="join", description="Join your current voice channel.")
    @app_commands.guild_only()
    @app_commands.checks.cooldown(1, 5.0)
    async def join(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        member = interaction.user
        if guild is None or not isinstance(member, discord.Member):
            await interaction.response.send_message(
                "This command can only be used in a server.",
                ephemeral=True,
            )
            return

        voice_state = member.voice
        if voice_state is None or not isinstance(
            voice_state.channel, discord.VocalGuildChannel
        ):
            await interaction.response.send_message(
                "Join a voice channel first.",
                ephemeral=True,
            )
            return

        channel = voice_state.channel
        bot_member = guild.me
        if bot_member is None:
            await interaction.response.send_message(
                "The bot's server member data is unavailable; try again shortly.",
                ephemeral=True,
            )
            return

        bot_permissions = channel.permissions_for(bot_member)
        if not bot_permissions.connect or not bot_permissions.speak:
            await interaction.response.send_message(
                "I need Connect and Speak permissions in that voice channel.",
                ephemeral=True,
            )
            return

        user_permissions = channel.permissions_for(member)
        if not user_permissions.connect:
            await interaction.response.send_message(
                "You do not have permission to connect to that voice channel.",
                ephemeral=True,
            )
            return

        try:
            voice_client = guild.voice_client
            if voice_client is not None:
                if voice_client.channel.id == channel.id:
                    await interaction.response.send_message(
                        f"I am already in **{channel.name}**.",
                        ephemeral=True,
                    )
                    return
                await voice_client.move_to(channel)
            else:
                await channel.connect()

            await interaction.response.send_message(f"Joined **{channel.name}**.")
        except discord.Forbidden:
            await interaction.response.send_message(
                "I need Connect and Speak permissions in that voice channel.",
                ephemeral=True,
            )
        except discord.ClientException:
            await interaction.response.send_message(
                "I could not change voice channels. The voice connection may be unavailable.",
                ephemeral=True,
            )
        except discord.HTTPException:
            await interaction.response.send_message(
                "Discord could not complete the voice connection. Try again shortly.",
                ephemeral=True,
            )


async def setup(bot):
    await bot.add_cog(Voice(bot))
