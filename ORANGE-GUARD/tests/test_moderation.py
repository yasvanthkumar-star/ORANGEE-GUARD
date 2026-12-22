import unittest
from types import SimpleNamespace
from unittest.mock import Mock

import discord

from cogs.moderation import _hierarchy_error


def member(user_id: int, role_position: int) -> Mock:
    value = Mock(spec=discord.Member)
    value.id = user_id
    value.top_role = role_position
    return value


class ModerationHierarchyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.guild = SimpleNamespace(
            owner_id=1,
            me=SimpleNamespace(id=99, top_role=10),
        )
        self.moderator = member(2, 5)
        self.interaction = SimpleNamespace(guild=self.guild, user=self.moderator)

    def test_requires_target_below_moderator_and_bot(self) -> None:
        self.assertIsNone(_hierarchy_error(self.interaction, member(3, 4)))
        self.assertEqual(
            _hierarchy_error(self.interaction, member(3, 5)),
            "The target must have a lower role than you.",
        )
        self.guild.me.top_role = 2
        self.assertEqual(
            _hierarchy_error(self.interaction, member(3, 2)),
            "The bot must have a role above the target to moderate them.",
        )

    def test_server_owner_bypasses_actor_role_order(self) -> None:
        owner = member(self.guild.owner_id, 1)
        interaction = SimpleNamespace(guild=self.guild, user=owner)

        self.assertIsNone(_hierarchy_error(interaction, member(3, 8)))


if __name__ == "__main__":
    unittest.main()
