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

    @patch("messaging.telegram_bot.record_edition")
    @patch("messaging.telegram_bot.build", return_value="newsletter")
    def test_edition_and_restart(self, build, check):
        self.update(1, "/start " + self.bot.code)
        self.update(2, "/tji")
        self.bot = Bot(self.base, self.send)
        self.update(2, "/tji")
        build.assert_called_once_with("2026-12-31", self.base, telegram=True)
        self.send.assert_called_with(123, "newsletter")
        check.assert_called_once_with(self.base, "2026-12-31")

    @patch("messaging.telegram_bot.record_edition")
    @patch("messaging.telegram_bot.build", side_effect=SystemExit)
    def test_empty(self, build, check):
        self.update(1, "/start " + self.bot.code)
        self.update(2, "/tji")
        check.assert_not_called()
        self.assertIn("No new", self.send.call_args.args[1])


class EditionTests(unittest.TestCase):
    @patch("processors.telegram_edition.requests.get")
    def test_internship(self, get):
        from processors.telegram_edition import internship
        get.return_value.content = b"""<li class="row"><h2>Developer Intern</h2>
        <time datetime="2026-12-30"></time><span class="row__company">Company</span>
        <div class="row__place">Hyderabad</div><a href="https://wa.me/share"></a>
        <a href="https://example.org/apply"></a></li>"""
        self.assertIsNone(internship("2026-12-29", {}))
        self.assertEqual(internship("2026-12-30", {})["url"], "https://example.org/apply")

    @patch("processors.telegram_edition.requests.post")
    def test_links(self, post):
        from processors.telegram_edition import render, ALIASES
        import os
        def create(*args, **kw):
            result = Mock()
            result.json.return_value = {"data":{"tiny_url":"https://tinyurl.com/" + kw["json"]["alias"]}}
            return result
        post.side_effect = create
        content = {k:dict(title=k, url="https://example.org/"+k) for k in ALIASES}
        with tempfile.TemporaryDirectory() as root:
            def edition():
                return render("2026-12-30", content, Path(root))
            with patch.dict(os.environ, TINYURL_API_KEY=""):
                raw = edition()
                self.assertEqual(raw.count("https://example.org/"), 4)
                self.assertIn("*PRO TIP:*", raw)
            with patch.dict(os.environ, TINYURL_API_KEY="mock"):
                body = edition()
                self.assertEqual(edition(), body)
                self.assertEqual(post.call_count, 4)
                for alias in ALIASES.values():
                    self.assertIn("https://tinyurl.com/" + alias + "-tji-654", body)
                headers = ["*#TJI 654*", "*TECH NEWS:*", "*INTERNSHIP UPDATE:*",
                           "*PLACEMENT UPDATE:*", "*PRO TIP:*", "*UPSKILL:*"]
                positions = [body.index(h) for h in headers]
                self.assertEqual(positions, sorted(positions))
