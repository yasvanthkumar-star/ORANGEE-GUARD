from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import discord
import pytest

from cogs.moderation import Moderation, _hierarchy_error


def _member(user_id: int, role_position: int) -> Mock:
    member = Mock(spec=discord.Member)
    member.id = user_id
    member.top_role = role_position
    member.mention = f"<@{user_id}>"
    return member


def _interaction(actor, guild):
    response = SimpleNamespace(send_message=AsyncMock())
    return SimpleNamespace(guild=guild, user=actor, response=response)


def _guild(bot_can_moderate: bool = True):
    return SimpleNamespace(
        id=1,
        owner_id=10,
        me=SimpleNamespace(
            id=99,
            top_role=10,
            guild_permissions=SimpleNamespace(moderate_members=bot_can_moderate),
        ),
    )


def test_hierarchy_rejects_self_owner_and_equal_or_higher_roles() -> None:
    actor = _member(20, 5)
    guild = _guild()
    interaction = _interaction(actor, guild)

    assert _hierarchy_error(interaction, actor) == "You cannot target yourself."
    assert _hierarchy_error(interaction, _member(guild.owner_id, 1)) == (
        "The server owner cannot be targeted."
    )
    assert _hierarchy_error(interaction, _member(21, 5)) == (
        "The target must have a lower role than you."
    )
    assert _hierarchy_error(interaction, _member(22, 4)) is None


@pytest.mark.asyncio
async def test_untimeout_rejects_members_without_active_timeout(database) -> None:
    actor = _member(20, 5)
    target = _member(21, 2)
    target.timed_out_until = None
    target.timeout = AsyncMock()
    interaction = _interaction(actor, _guild())
    cog = Moderation(SimpleNamespace(db=database))

    await Moderation.untimeout.callback(cog, interaction, target, None)

    target.timeout.assert_not_awaited()
    interaction.response.send_message.assert_awaited_once()
    assert "does not have an active timeout" in (
        interaction.response.send_message.await_args.args[0].lower()
    )


@pytest.mark.asyncio
async def test_untimeout_clears_active_timeout_and_records_event(database) -> None:
    actor = _member(20, 5)
    target = _member(21, 2)
    target.timed_out_until = discord.utils.utcnow() + timedelta(minutes=5)
    target.timeout = AsyncMock()
    interaction = _interaction(actor, _guild())
    cog = Moderation(SimpleNamespace(db=database))

    await Moderation.untimeout.callback(cog, interaction, target, "case resolved")

    target.timeout.assert_awaited_once()
    assert target.timeout.await_args.args == (None,)
    events = await database.get_security_events(1, limit=1)
    assert events[0]["event_type"] == "moderation_untimeout"
    assert "case resolved" not in events[0]["details"]


@pytest.mark.asyncio
async def test_untimeout_stops_when_bot_lacks_moderate_members(database) -> None:
    actor = _member(20, 5)
    target = _member(21, 2)
    target.timed_out_until = discord.utils.utcnow() + timedelta(minutes=5)
    target.timeout = AsyncMock()
    interaction = _interaction(actor, _guild(bot_can_moderate=False))
    cog = Moderation(SimpleNamespace(db=database))

    await Moderation.untimeout.callback(cog, interaction, target, None)

    target.timeout.assert_not_awaited()
    assert "missing the moderate members permission" in (
        interaction.response.send_message.await_args.args[0].lower()
    )
