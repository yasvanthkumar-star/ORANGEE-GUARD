from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import discord
import pytest

from cogs.antispam import AntiSpam


def _member(user_id: int, *, bot: bool = False) -> Mock:
    member = Mock(spec=discord.Member)
    member.id = user_id
    member.bot = bot
    return member


def _message(guild, author, content: str, message_id: int):
    return SimpleNamespace(
        guild=guild,
        author=author,
        content=content,
        id=message_id,
        channel="#general",
        mentions=[],
        role_mentions=[],
        mention_everyone=False,
        delete=AsyncMock(),
    )


@pytest.mark.asyncio
async def test_duplicate_burst_deletes_only_the_threshold_message(database) -> None:
    guild = SimpleNamespace(id=12, owner_id=1)
    cog = AntiSpam(SimpleNamespace(db=database))
    author = _member(40)
    messages = [
        _message(guild, author, "repeated text", message_id)
        for message_id in range(1, 5)
    ]

    for message in messages:
        await cog.on_message(message)

    assert [message.delete.await_count for message in messages] == [0, 0, 0, 1]
    events = await database.get_security_events(guild.id, limit=5)
    assert len(events) == 1
    assert events[0]["event_type"] == "anti_spam"
    assert "repeated text" not in events[0]["details"]


@pytest.mark.asyncio
async def test_mention_spam_triggers_immediately_at_profile_threshold(database) -> None:
    guild = SimpleNamespace(id=12, owner_id=1)
    message = _message(guild, _member(41), "hello", 50)
    message.mentions = [object() for _ in range(8)]
    cog = AntiSpam(SimpleNamespace(db=database))

    await cog.on_message(message)

    message.delete.assert_awaited_once()


@pytest.mark.asyncio
async def test_bot_dm_and_whitelisted_messages_are_ignored(database) -> None:
    guild = SimpleNamespace(id=12, owner_id=1)
    cog = AntiSpam(SimpleNamespace(db=database))
    bot_message = _message(guild, _member(42, bot=True), "spam", 1)
    dm_message = _message(None, _member(43), "spam", 2)
    whitelisted_author = _member(44)
    await database.add_whitelisted_user(guild.id, whitelisted_author.id, guild.owner_id)
    whitelisted_message = _message(guild, whitelisted_author, "spam", 3)

    await cog.on_message(bot_message)
    await cog.on_message(dm_message)
    await cog.on_message(whitelisted_message)

    bot_message.delete.assert_not_awaited()
    dm_message.delete.assert_not_awaited()
    whitelisted_message.delete.assert_not_awaited()
