import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch
from messaging.telegram_bot import Bot, IST


class TelegramTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.send = Mock()
        self.bot = Bot(self.base, self.send)

    def update(self, number, text, user=123, kind="private"):
        self.bot.handle(dict(update_id=number, message={
            "chat":{"type":kind, "id":user}, "from":{"id":user}, "text":text,
            "date":datetime(2027, 1, 1, 0, 1, tzinfo=IST).timestamp()}))

    @patch("messaging.telegram_bot.build")
    def test_private_pairing(self, build):
        self.update(1, "/start wrong")
        self.update(2, "/start " + self.bot.code, kind="group")
        self.send.assert_not_called()
        self.update(3, "/start " + self.bot.code)
        self.update(4, "/tji", user=456)
        build.assert_not_called()
        self.send.assert_called_once()

    @patch("messaging.telegram_bot.check")
    @patch("messaging.telegram_bot.build", return_value="newsletter")
    def test_edition_and_restart(self, build, check):
        self.update(1, "/start " + self.bot.code)
        self.update(2, "/tji")
        self.bot = Bot(self.base, self.send)
        self.update(2, "/tji")
        build.assert_called_once_with("2026-12-31", self.base, telegram=True)
        self.send.assert_called_with(123, "newsletter")
        check.assert_called_once_with(self.base / "data", record=True)

    @patch("messaging.telegram_bot.check")
    @patch("messaging.telegram_bot.build", side_effect=SystemExit)
    def test_empty(self, build, check):
        self.update(1, "/start " + self.bot.code)
        self.update(2, "/tji")
        check.assert_not_called()
        self.assertIn("No new", self.send.call_args.args[1])
