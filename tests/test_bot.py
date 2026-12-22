"""Offline tests: no token, no network login, no Discord connection."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import bot as sheikh  # noqa: E402


class TestBotConfig(unittest.TestCase):
    def test_token_comes_from_env_only(self):
        self.assertEqual(sheikh.TOKEN_ENV_VAR, "DISCORD_BOT_TOKEN")
        with open(os.path.join(os.path.dirname(__file__), "..", "bot.py"),
                  encoding="utf-8") as fh:
            source = fh.read()
        self.assertIn("os.environ.get(TOKEN_ENV_VAR", source)

    def test_intents_are_least_privilege(self):
        intents = sheikh.build_intents()
        self.assertTrue(intents.message_content)
        self.assertFalse(intents.presences)
        self.assertFalse(intents.members)

    def test_commands_registered(self):
        names = {cmd.name for cmd in sheikh.bot.commands}
        for expected in ("سلام", "کمک", "بیا", "برو", "بگو"):
            self.assertIn(expected, names)

    def test_help_identifies_as_sheikh_jassim_and_is_honest(self):
        self.assertIn("شیخ جاسم", sheikh.HELP_TEXT)
        self.assertIn("نمی‌شنوم", sheikh.HELP_TEXT)

    def test_speak_length_is_capped(self):
        self.assertGreater(sheikh.MAX_SPEAK_CHARS, 0)
        self.assertLessEqual(sheikh.MAX_SPEAK_CHARS, 200)

    def test_main_without_token_fails_cleanly(self):
        old = os.environ.pop("DISCORD_BOT_TOKEN", None)
        try:
            self.assertEqual(sheikh.main(), 1)
        finally:
            if old is not None:
                os.environ["DISCORD_BOT_TOKEN"] = old


if __name__ == "__main__":
    unittest.main()
