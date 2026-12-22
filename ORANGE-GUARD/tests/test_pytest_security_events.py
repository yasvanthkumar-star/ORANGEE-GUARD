from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import discord
import pytest

from cogs.logging import SecurityLogging


def _audit_entry(guild, actor_id: int, action, target_id: int):
    return SimpleNamespace(
        guild=guild,
        user_id=actor_id,
        action=action,
        target=SimpleNamespace(id=target_id),
        before=SimpleNamespace(timed_out_until=None),
        after=SimpleNamespace(timed_out_until=None),
        reason="password=not-for-logs",
    )


@pytest.mark.asyncio
async def test_external_kick_audit_entry_logs_actor_and_target_without_reason(database) -> None:
    guild = SimpleNamespace(id=60)
    cog = SecurityLogging(SimpleNamespace(db=database, user=SimpleNamespace(id=99)))

    await cog.on_audit_log_entry_create(
        _audit_entry(guild, 40, discord.AuditLogAction.kick, 50)
    )

    events = await database.get_security_events(guild.id)
    assert events[0]["event_type"] == "moderation_kick"
    assert events[0]["actor_id"] == 40
    assert "50" in events[0]["details"]
    assert "not-for-logs" not in events[0]["details"]


@pytest.mark.asyncio
async def test_own_bot_audit_actions_are_not_duplicated(database) -> None:
    guild = SimpleNamespace(id=61)
    cog = SecurityLogging(SimpleNamespace(db=database, user=SimpleNamespace(id=99)))

    await cog.on_audit_log_entry_create(
        _audit_entry(guild, 99, discord.AuditLogAction.ban, 50)
    )

    assert await database.get_security_events(guild.id) == []


@pytest.mark.asyncio
async def test_message_delete_event_stores_metadata_only(database) -> None:
    guild = SimpleNamespace(id=62)
    bot = SimpleNamespace(db=database, user=SimpleNamespace(id=99))
    cog = SecurityLogging(bot)
    message = Mock(spec=discord.Message)
    message.guild = guild
    message.author = SimpleNamespace(id=41, bot=False)
    message.channel = SimpleNamespace(id=42)
    message.id = 43
    message.content = "token=private-value"

    await cog.on_message_delete(message)

    events = await database.get_security_events(guild.id)
    assert events[0]["event_type"] == "message_deleted"
    assert "private-value" not in events[0]["details"]
    assert message.content not in events[0]["details"]


@pytest.mark.asyncio
async def test_timeout_audit_event_logs_set_and_removed_states(database) -> None:
    guild = SimpleNamespace(id=63)
    cog = SecurityLogging(SimpleNamespace(db=database, user=SimpleNamespace(id=99)))
    before = SimpleNamespace(timed_out_until=None)
    after = SimpleNamespace(
        timed_out_until=discord.utils.utcnow() + timedelta(minutes=5)
    )
    entry = _audit_entry(guild, 40, discord.AuditLogAction.member_update, 50)
    entry.before = before
    entry.after = after

    await cog.on_audit_log_entry_create(entry)

    events = await database.get_security_events(guild.id)
    assert events[0]["event_type"] == "moderation_timeout_set"
