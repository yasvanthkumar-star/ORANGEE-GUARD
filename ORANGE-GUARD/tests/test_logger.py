import unittest
from types import SimpleNamespace
from unittest.mock import Mock

import discord

from cogs.logging import SecurityLogging
from utils.logger import _event_category, log_security_event, redact_sensitive_details


class LoggerPrivacyTests(unittest.TestCase):
    def test_redacts_sensitive_key_value_pairs(self) -> None:
        details = "password=hunter2 token: abc123 Authorization: Bearer private-value"
        redacted = redact_sensitive_details(details)

        self.assertNotIn("hunter2", redacted)
        self.assertNotIn("abc123", redacted)
        self.assertNotIn("private-value", redacted)
        self.assertEqual(redacted.count("[REDACTED]"), 3)

    def test_redacts_discord_token_shaped_values(self) -> None:
        token = f"{'A' * 26}.{'B' * 8}.{'C' * 30}"

        self.assertNotIn(token, redact_sensitive_details(f"accidental token: {token}"))

    def test_routes_event_types_to_categories(self) -> None:
        self.assertEqual(_event_category("member_joined"), "member")
        self.assertEqual(_event_category("member_banned"), "member")
        self.assertEqual(_event_category("message_deleted"), "message")
        self.assertEqual(_event_category("role_updated"), "role")
        self.assertEqual(_event_category("channel_deleted"), "channel")
        self.assertEqual(_event_category("moderation_kick"), "moderation")
        self.assertEqual(_event_category("anti_nuke_mass_ban"), "moderation")
        self.assertIsNone(_event_category("anti_raid_lockdown"))


class InMemoryDatabase:
    def __init__(self) -> None:
        self.settings = {}
        self.events = []
        self.setting_reads = []

    async def get_setting(self, guild_id: int, key: str):
        self.setting_reads.append(key)
        return self.settings.get(key)

    async def record_security_event(
        self, guild_id, event_type, severity, actor_id, details, created_at
    ) -> None:
        self.events.append(
            {
                "guild_id": guild_id,
                "event_type": event_type,
                "details": details,
            }
        )


class LoggerEventTests(unittest.IsolatedAsyncioTestCase):
    async def test_redacted_details_are_saved(self) -> None:
        database = InMemoryDatabase()
        bot = SimpleNamespace(db=database)
        guild = SimpleNamespace(id=1)

        await log_security_event(
            bot,
            guild,
            "moderation_action",
            "password=hunter2 token=abc123",
        )

        self.assertNotIn("hunter2", database.events[0]["details"])
        self.assertNotIn("abc123", database.events[0]["details"])

    async def test_deleted_message_content_is_not_logged(self) -> None:
        database = InMemoryDatabase()
        bot = SimpleNamespace(db=database)
        cog = SecurityLogging(bot)
        message = Mock(spec=discord.Message)
        message.guild = SimpleNamespace(id=1)
        message.author = SimpleNamespace(bot=False, id=2)
        message.channel = SimpleNamespace(id=3)
        message.id = 4
        message.content = "password=hunter2 token=abc123"

        await cog.on_message_delete(message)

        details = database.events[0]["details"]
        self.assertEqual(database.events[0]["event_type"], "message_deleted")
        self.assertNotIn("hunter2", details)
        self.assertNotIn("abc123", details)
        self.assertNotIn(message.content, details)

    async def test_disabled_category_stays_off_despite_shared_fallback(self) -> None:
        database = InMemoryDatabase()
        database.settings = {
            "logging_message_channel_id": "disabled",
            "log_channel_id": "123",
        }
        bot = SimpleNamespace(db=database)
        guild = SimpleNamespace(id=1)

        await log_security_event(bot, guild, "message_deleted", "metadata only")

        self.assertEqual(database.setting_reads, ["logging_message_channel_id"])
        self.assertEqual(len(database.events), 1)


if __name__ == "__main__":
    unittest.main()
