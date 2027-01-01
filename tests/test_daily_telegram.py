"""Calendar and delivery tests. No external calls or Telegram sends."""
from datetime import datetime, timedelta
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from messaging.telegram_bot import Bot, IST
from processors.telegram_edition import edition_number


class DailyEditionTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.send = Mock()
        self.bot = Bot(self.root, self.send)
        self.bot.state["owner"] = 100
        self.bot.save()

    def command(self, now, index, text="/tji"):
        self.bot.handle(dict(update_id=index, message=dict(
            chat=dict(id=100, type="private"), text=text, date=now.timestamp(),
            **{"from": {"id": 100}})))

    @patch("messaging.telegram_bot.dotenv_values", return_value={"TINYURL_API_KEY":""})
    @patch("processors.telegram_sources.choose")
    def test_daily_command_for_thirty_days(self, choose, settings):
        def fresh(day, kind, history):
            return dict(title=f"{kind} for {day}", url=f"https://example.org/{day}/{kind}")
        choose.side_effect = fresh
        start = datetime(2026, 12, 31, 0, 1, tzinfo=IST)
        for offset in range(30):
            now = start + timedelta(days=offset)
            self.command(now, 1+2*offset)
            body = self.send.call_args.args[1]
            self.assertTrue(body.startswith(f"*#TJI {911 + offset}*"))
            day = now.date().isoformat()
            self.assertEqual(body.count("https://example.org/" + day + "/"), 4)
            for title in ("TECH NEWS", "INTERNSHIP UPDATE", "PLACEMENT UPDATE", "PRO TIP", "UPSKILL"):
                self.assertEqual(body.count("*" + title + ":*"), 1)
            self.bot = Bot(self.root, self.send)
            self.command(now + timedelta(hours=12), 2+2*offset, "/saved")
            self.assertEqual(self.send.call_args.args[1], body)
        self.assertEqual(choose.call_count, 120)

    def test_number_stable_across_gaps_and_leap_day(self):
        self.assertEqual(edition_number("2026-12-25"), 905)
        self.assertEqual(edition_number("2026-12-31"), 911)
        self.assertEqual(edition_number("2027-01-01"), 912)
        self.assertEqual(edition_number("2028-03-01") - edition_number("2028-02-28"), 2)

    @patch("messaging.telegram_bot.dotenv_values", return_value={"TINYURL_API_KEY":""})
    @patch("processors.telegram_sources.choose")
    def test_new_text_refreshes_complete_edition(self, choose, settings):
        now = datetime(2027, 1, 1, 13, 30, tzinfo=IST)
        for index in (1, 2):
            choose.side_effect = lambda day, kind, history: dict(
                title=kind, url=f"https://example.org/{index}/{kind}")
            self.command(now, index, "hi")
            self.assertEqual(self.send.call_args.args[1].count(f"https://example.org/{index}/"),4)
        self.assertEqual(choose.call_count, 8)
