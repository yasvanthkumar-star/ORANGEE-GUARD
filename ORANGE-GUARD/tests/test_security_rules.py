import unittest

from utils.security_rules import (
    SpamThresholds,
    add_message_sample,
    detect_spam,
)


class SecurityRulesTests(unittest.TestCase):
    def setUp(self) -> None:
        self.thresholds = SpamThresholds(
            duplicate_messages=3,
            mention_limit=5,
            links_per_message=3,
            link_messages=3,
        )

    def test_duplicate_detection_normalizes_case_and_whitespace(self) -> None:
        recent = []
        add_message_sample(recent, "Hello   WORLD", 1.0)
        add_message_sample(recent, "hello world", 2.0)

        self.assertEqual(
            detect_spam(" HELLO world ", 0, 3.0, recent, self.thresholds),
            "duplicate messages",
        )

    def test_old_duplicates_do_not_count(self) -> None:
        recent = [(1.0, "repeat", 0), (2.0, "repeat", 0)]

        self.assertIsNone(
            detect_spam("repeat", 0, 20.0, recent, self.thresholds)
        )

    def test_mention_spam_uses_configured_threshold(self) -> None:
        self.assertIsNone(
            detect_spam("hello", 4, 1.0, [], self.thresholds)
        )
        self.assertEqual(
            detect_spam("hello", 5, 1.0, [], self.thresholds),
            "mention spam",
        )

    def test_links_need_a_burst_or_multiple_links_in_one_message(self) -> None:
        recent = [(1.0, "first https://a.test", 1), (2.0, "second https://b.test", 1)]
        self.assertEqual(
            detect_spam("third https://c.test", 0, 3.0, recent, self.thresholds),
            "link spam",
        )
        self.assertEqual(
            detect_spam(
                "https://a.test https://b.test https://c.test",
                0,
                3.0,
                [],
                self.thresholds,
            ),
            "link spam",
        )

    def test_single_link_is_not_flagged(self) -> None:
        self.assertIsNone(
            detect_spam("Here is a link https://example.test", 0, 1.0, [], self.thresholds)
        )

    def test_discord_invites_are_counted_as_links(self) -> None:
        self.assertEqual(
            detect_spam(
                "discord.gg/one discord.gg/two discord.gg/three",
                0,
                1.0,
                [],
                self.thresholds,
            ),
            "link spam",
        )


if __name__ == "__main__":
    unittest.main()
