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
            self.command(now + timedelta(hours=12), 2+2*offset)
            self.assertEqual(self.send.call_args.args[1], body)
        self.assertEqual(choose.call_count, 120)

    def test_number_stable_across_gaps_and_leap_day(self):
        self.assertEqual(edition_number("2026-12-25"), 905)
        self.assertEqual(edition_number("2026-12-31"), 911)
        self.assertEqual(edition_number("2027-01-01"), 912)
        self.assertEqual(edition_number("2028-03-01") - edition_number("2028-02-28"), 2)

    @patch("messaging.telegram_bot.Bot.load_settings")
    @patch("messaging.telegram_bot.record_edition")
    @patch("messaging.telegram_bot.build", return_value="complete digest")
    def test_daily_once_and_controls(self, build, record, settings):
        morning = datetime(2027, 1, 1, 13, 0, tzinfo=IST)
        self.bot.daily_tick(morning)
        build.assert_not_called()
        self.command(morning, 1, "/daily on")
        self.send.reset_mock()
        self.bot.daily_tick(morning - timedelta(minutes=21))
        build.assert_not_called()
        self.bot.daily_tick(morning - timedelta(minutes=20))
        self.bot.daily_tick(morning - timedelta(seconds=1))
        self.send.assert_not_called()
        build.assert_called_once()
        build.reset_mock()
        self.bot.daily_tick(morning)
        self.bot = Bot(self.root, self.send)
        self.bot.daily_tick(morning + timedelta(hours=3))
        build.assert_called_once_with("2027-01-01", self.root, telegram=True)
        self.bot.daily_tick(morning + timedelta(days=1, hours=4))
        self.assertEqual(build.call_args.args[0], "2027-01-02")
        self.command(morning, 3, "/daily off")
        self.bot.daily_tick(morning + timedelta(days=2))
        self.assertEqual(build.call_count, 2)

    @patch("messaging.telegram_bot.Bot.load_settings")
    @patch("messaging.telegram_bot.record_edition")
    @patch("messaging.telegram_bot.build", side_effect=[SystemExit(), "retry succeeded"])
    def test_retries_without_stale_edition(self, build, record, settings):
        morning = datetime(2027, 1, 1, 13, tzinfo=IST)
        self.command(morning, 1, "/daily on")
        self.send.reset_mock()
        self.bot.daily_tick(morning)
        self.bot = Bot(self.root, self.send)
        self.bot.daily_tick(morning + timedelta(minutes=10))
        self.send.assert_not_called()
        record.assert_not_called()
        self.bot.daily_tick(morning + timedelta(hours=1))
        self.send.assert_called_once_with(100, "retry succeeded")
        record.assert_called_once_with(self.root, "2027-01-01")

    @patch("messaging.telegram_bot.Bot.load_settings")
    @patch("messaging.telegram_bot.record_edition")
    @patch("messaging.telegram_bot.build", return_value="requested edition")
    def test_manual_request_does_not_suppress_scheduled_message(self, build, record, settings):
        morning = datetime(2027, 1, 3, 13, tzinfo=IST)
        self.command(morning, 1, "/daily on")
        self.command(morning - timedelta(hours=1), 2)
        self.bot.daily_tick(morning)
        self.bot = Bot(self.root, self.send)
        self.bot.daily_tick(morning + timedelta(hours=1))
        self.assertEqual(build.call_count, 2)
        self.assertEqual(self.bot.state["last_scheduled"], "2027-01-03")
        self.assertEqual(record.call_count, 2)

    @patch("messaging.telegram_bot.Bot.load_settings")
    @patch("messaging.telegram_bot.record_edition")
    @patch("messaging.telegram_bot.build", side_effect=[SystemExit(), SystemExit(), SystemExit(), "fresh"])
    def test_one_delay_alert_then_recovery_across_restarts(self, build, record, settings):
        due = datetime(2027, 1, 1, 13, tzinfo=IST)
        self.command(due, 1, "/daily on")
        self.send.reset_mock()
        for minutes in (0, 20, 40, 60, 80):
            self.bot = Bot(self.root, self.send)
            self.bot.daily_tick(due + timedelta(minutes=minutes))
        self.assertEqual(self.send.call_count, 2)
        self.assertIn("delayed", self.send.call_args_list[0].args[1])
        self.send.assert_called_with(100, "fresh")
        record.assert_called_once_with(self.root, "2027-01-01")
