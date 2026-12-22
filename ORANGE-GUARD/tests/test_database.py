import unittest

from database.database import Database


class DatabaseTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.db = Database(":memory:")
        await self.db.initialize()

    async def asyncTearDown(self) -> None:
        await self.db.close()

    async def test_warnings_and_security_events_are_persisted(self) -> None:
        warning_id = await self.db.add_warning(10, 20, 30, "test reason", "2026-01-01T00:00:00+00:00")
        warnings = await self.db.get_warnings(10, 20)
        self.assertEqual(warnings[0]["id"], warning_id)
        self.assertEqual(warnings[0]["reason"], "test reason")

        await self.db.record_security_event(
            10, "test_event", "INFO", 30, "details", "2026-01-01T00:00:00+00:00"
        )
        events = await self.db.get_security_events(10)
        self.assertEqual(events[0]["event_type"], "test_event")

    async def test_trust_and_whitelist_are_guild_scoped(self) -> None:
        await self.db.add_trusted_user(10, 20, 30)
        await self.db.add_whitelisted_user(10, 21, 30)

        self.assertTrue(await self.db.is_trusted(10, 20))
        self.assertFalse(await self.db.is_trusted(11, 20))
        self.assertTrue(await self.db.is_whitelisted(10, 21))
        self.assertTrue(await self.db.remove_trusted_user(10, 20))
        self.assertFalse(await self.db.is_trusted(10, 20))

    async def test_lockdown_state_preserves_unspecified_permission(self) -> None:
        await self.db.save_lockdown_state(10, 40, None)
        rows = await self.db.get_lockdown_states(10)

        self.assertEqual(len(rows), 1)
        self.assertIsNone(rows[0]["previous_send_messages"])

        await self.db.delete_lockdown_state(10, 40)
        self.assertEqual(await self.db.get_lockdown_states(10), [])


if __name__ == "__main__":
    unittest.main()
