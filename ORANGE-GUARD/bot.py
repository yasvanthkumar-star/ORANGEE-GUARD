import logging

import discord
from discord import app_commands
from discord.ext import commands

from config import BOT_OWNER_IDS, DATABASE_PATH, DISCORD_TOKEN, SYNC_GUILD_ID
from database.database import Database
from utils.logger import configure_logging


class OrangeGuard(commands.Bot):
    def __init__(self) -> None:
        intents = discord.Intents.default()
        intents.members = True
        intents.moderation = True
        intents.message_content = True
        super().__init__(command_prefix=commands.when_mentioned, intents=intents)
        self.db = Database(DATABASE_PATH)

    async def setup_hook(self) -> None:
        await self.db.initialize()
        for extension in (
            "cogs.moderation",
            "cogs.antispam",
            "cogs.antiraid",
            "cogs.antinuke",
            "cogs.logging",
            "cogs.security",
            "cogs.voice",
        ):
            await self.load_extension(extension)

    async def close(self) -> None:
        await super().close()
        await self.db.close()


bot = OrangeGuard()


@bot.event
async def on_ready() -> None:
    from utils.permissions import missing_bot_permissions

    if bot.user:
        logging.info("Connected as %s (ID %s)", bot.user, bot.user.id)
    try:
        if SYNC_GUILD_ID:
            guild = discord.Object(id=SYNC_GUILD_ID)
            bot.tree.copy_global_to(guild=guild)
            synced = await bot.tree.sync(guild=guild)
            logging.info(
                "Synced %d application commands to development guild %s",
                len(synced),
                SYNC_GUILD_ID,
            )
        else:
            synced = await bot.tree.sync()
            logging.info("Synced %d global application commands", len(synced))
        if bot.user:
            print(f"Bot online: {bot.user}")
            print(f"Synced {len(synced)} slash commands")
    except (discord.HTTPException, discord.Forbidden) as exc:
        logging.error("Slash-command sync failed: %s", exc)
        print(f"Slash-command sync error: {exc}")
    except Exception as exc:
        logging.exception("Unexpected slash-command sync failure")
        print(f"Slash-command sync error: {exc}")

    for guild in bot.guilds:
        missing = missing_bot_permissions(guild)
        if missing:
            logging.warning(
                "Orange Guard is missing permissions in %s (%s): %s",
                guild.name,
                guild.id,
                ", ".join(missing),
            )


@bot.event
async def on_guild_join(guild: discord.Guild) -> None:
    from utils.permissions import missing_bot_permissions

    missing = missing_bot_permissions(guild)
    if missing:
        logging.warning(
            "Orange Guard is missing permissions in %s (%s): %s",
            guild.name,
            guild.id,
            ", ".join(missing),
        )


@bot.tree.error
async def on_app_command_error(
    interaction: discord.Interaction,
    error: app_commands.AppCommandError,
) -> None:
    if isinstance(error, app_commands.CommandOnCooldown):
        message = f"Please wait {error.retry_after:.1f} seconds before using this command again."
    elif isinstance(error, app_commands.MissingPermissions):
        message = "You do not have the Discord permissions required for this command."
    elif isinstance(error, app_commands.CheckFailure):
        message = "You are not allowed to use this command."
    else:
        logging.error(
            "Application command failed: %s",
            error,
            exc_info=(type(error), error, error.__traceback__),
        )
        message = "The command failed. The error has been recorded for the bot operator."

    if interaction.response.is_done():
        await interaction.followup.send(message, ephemeral=True)
    else:
        await interaction.response.send_message(message, ephemeral=True)


def main() -> None:
    configure_logging()
    if not DISCORD_TOKEN:
        raise RuntimeError(
            "DISCORD_TOKEN is missing. Set it in the environment or in the local .env file."
        )
    if not BOT_OWNER_IDS:
        logging.warning("BOT_OWNER_IDS is empty; only each server owner can manage security settings.")
    bot.run(DISCORD_TOKEN, log_handler=None)


if __name__ == "__main__":
    main()
