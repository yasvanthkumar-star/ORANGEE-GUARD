from types import SimpleNamespace

import pytest

from utils.permissions import (
    REQUIRED_BOT_PERMISSIONS,
    can_bot_moderate,
    is_exempt,
    is_filter_exempt,
    is_security_manager,
    missing_bot_permissions,
)


def _guild_permissions(**overrides):
    values = {name: True for name in REQUIRED_BOT_PERMISSIONS}
    values.update(overrides)
    return SimpleNamespace(**values)


def test_missing_bot_permissions_reports_only_missing_flags() -> None:
    guild = SimpleNamespace(
        me=SimpleNamespace(
            guild_permissions=_guild_permissions(manage_channels=False, view_audit_log=False)
        )
    )

    assert set(missing_bot_permissions(guild)) == {"manage_channels", "view_audit_log"}


def test_missing_bot_member_reports_all_required_permissions() -> None:
    guild = SimpleNamespace(me=None)

    assert set(missing_bot_permissions(guild)) == set(REQUIRED_BOT_PERMISSIONS)


@pytest.mark.parametrize(
    ("target_id", "target_role", "expected"),
    [(3, 2, True), (3, 5, False), (10, 1, False), (99, 1, False)],
)
def test_bot_hierarchy_protects_owner_self_and_higher_roles(
    target_id: int, target_role: int, expected: bool
) -> None:
    guild = SimpleNamespace(owner_id=10, me=SimpleNamespace(id=99, top_role=4))
    target = SimpleNamespace(id=target_id, top_role=target_role)

    assert can_bot_moderate(guild, target) is expected


@pytest.mark.asyncio
async def test_security_manager_is_guild_owner_only(database) -> None:
    owner_interaction = SimpleNamespace(
        guild=SimpleNamespace(owner_id=7),
        user=SimpleNamespace(id=7),
    )
    other_interaction = SimpleNamespace(
        guild=SimpleNamespace(owner_id=7),
        user=SimpleNamespace(id=8),
    )
    dm_interaction = SimpleNamespace(guild=None, user=SimpleNamespace(id=7))

    assert await is_security_manager(owner_interaction) is True
    assert await is_security_manager(other_interaction) is False
    assert await is_security_manager(dm_interaction) is False


@pytest.mark.asyncio
async def test_trusted_and_whitelist_exemptions_have_distinct_scopes(database) -> None:
    guild = SimpleNamespace(id=1, owner_id=100)
    trusted = SimpleNamespace(id=20)
    whitelisted = SimpleNamespace(id=21)
    await database.add_trusted_user(guild.id, trusted.id, 100)
    await database.add_whitelisted_user(guild.id, whitelisted.id, 100)

    assert await is_exempt(database, guild, trusted) is True
    assert await is_filter_exempt(database, guild, trusted) is True
    assert await is_exempt(database, guild, whitelisted) is False
    assert await is_filter_exempt(database, guild, whitelisted) is True
    assert await is_filter_exempt(database, guild, SimpleNamespace(id=22)) is False
