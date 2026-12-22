import pytest

from database.database import Database


@pytest.mark.asyncio
async def test_database_requires_initialization() -> None:
    db = Database(":memory:")

    with pytest.raises(RuntimeError, match="not initialized"):
        await db.get_setting(1, "security_level")


@pytest.mark.asyncio
async def test_settings_upsert_and_remain_guild_scoped(database: Database) -> None:
    await database.set_setting(10, "security_level", "low")
    await database.set_setting(10, "security_level", "high")
    await database.set_setting(11, "security_level", "extreme")

    assert await database.get_setting(10, "security_level") == "high"
    assert await database.get_setting(11, "security_level") == "extreme"
    assert await database.get_setting(12, "security_level") is None


@pytest.mark.asyncio
async def test_warning_history_is_newest_first_and_obeys_limit(database: Database) -> None:
    for reason in ("first", "second", "third"):
        await database.add_warning(20, 30, 40, reason, "2026-01-01T00:00:00+00:00")

    warnings = await database.get_warnings(20, 30, limit=2)
    other_guild_warnings = await database.get_warnings(21, 30)

    assert [row["reason"] for row in warnings] == ["third", "second"]
    assert other_guild_warnings == []


@pytest.mark.asyncio
async def test_duplicate_trust_entries_are_idempotent_and_removal_reports_state(
    database: Database,
) -> None:
    await database.add_trusted_user(1, 2, 3)
    await database.add_trusted_user(1, 2, 4)

    assert await database.list_trusted_users(1) == [2]
    assert await database.remove_trusted_user(1, 2) is True
    assert await database.remove_trusted_user(1, 2) is False


@pytest.mark.asyncio
async def test_lockdown_state_is_not_overwritten_on_repeated_lock(database: Database) -> None:
    await database.save_lockdown_state(1, 99, None)
    await database.save_lockdown_state(1, 99, True)

    rows = await database.get_lockdown_states(1)
    assert len(rows) == 1
    assert rows[0]["previous_send_messages"] is None
