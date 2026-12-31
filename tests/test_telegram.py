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
        build.assert_called_once_with("2027-01-01", self.base, telegram=True)
        self.send.assert_called_with(123, "newsletter")
        check.assert_called_once_with(self.base, "2027-01-01")

    @patch("messaging.telegram_bot.record_edition")
    @patch("messaging.telegram_bot.build", side_effect=SystemExit)
    def test_empty(self, build, check):
        self.update(1, "/start " + self.bot.code)
        self.update(2, "/tji")
        check.assert_not_called()
        self.assertIn("No new", self.send.call_args.args[1])


class EditionTests(unittest.TestCase):
    @patch("processors.telegram_sources.requests.get")
    def test_internship(self, get):
        from processors.telegram_sources import choose
        get.return_value.content = b"""<li class="row"><h2>Developer Intern</h2>
        <time datetime="2026-12-30"></time><span class="row__company">Company</span>
        <div class="row__place">Hyderabad</div><div class="row__exp">Freshers welcome</div><a href="https://wa.me/share"></a>
        <a class="btn" href="https://example.org/apply"></a></li>"""
        self.assertIsNone(choose("2026-12-29", "internships", {}))
        self.assertEqual(choose("2026-12-30", "internships", {})["url"], "https://example.org/apply")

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
                    self.assertIn("https://tinyurl.com/" + alias + "-tji-910", body)
                headers = ["*#TJI 910*", "*TECH NEWS:*", "*INTERNSHIP UPDATE:*",
                           "*PLACEMENT UPDATE:*", "*PRO TIP:*", "*UPSKILL:*"]
                positions = [body.index(h) for h in headers]
                self.assertEqual(positions, sorted(positions))


class AutomaticEditionTests(unittest.TestCase):
    @patch("processors.telegram_sources.choose")
    def test_rebuild_ignores_legacy_and_retries_missing(self, choose):
        from processors.telegram_sources import generate, edition_path, MissingSources
        from processors.telegram_edition import ALIASES
        import os
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, TINYURL_API_KEY=""):
            base = Path(tmp)
            day = "2026-12-30"
            (base / (day + ".json")).write_text('{"manual":true}')
            pool = {key:dict(title=key, url="https://example.org/"+key) for key in ALIASES}
            internship = pool.pop("internships")
            choose.side_effect = lambda day, kind, history: pool.get(kind)
            with self.assertRaises(MissingSources):
                generate(day, base, lambda *_: None)
            self.assertFalse(edition_path(base, day).exists())
            fallback = Mock(return_value=internship)
            body = generate(day, base, fallback)
            fallback.assert_called_once()
            self.assertIn("https://example.org/internships", body)
            self.assertNotIn("upskill_articles", body.split("*PRO TIP:*")[1].split("*UPSKILL:*")[0])
            choose.reset_mock()
            self.assertEqual(body, generate(day, base, fallback))
            choose.assert_not_called()

    @patch("processors.telegram_sources.get")
    def test_feed_timezone_and_duplicate(self, get):
        from processors.telegram_sources import choose
        from processors.freshness import keys
        def entry(hour):
            return (f"<item><title>Item {hour}</title><link>https://example.org/{hour}</link>"
                    f"<pubDate>Wed, 30 Dec 2026 {hour}:00:00 +0000</pubDate></item>")
        get.return_value = ("<rss>" + "".join(map(entry, [19,18,17])) + "</rss>").encode()
        first = choose("2026-12-30", "tech_news", set())
        self.assertEqual(first["title"], "Item 18")
        self.assertEqual(choose("2026-12-30", "tech_news", keys(first, True))["title"], "Item 17")


class DateCommandTests(unittest.TestCase):
    def test_day_and_year_boundary(self):
        from messaging.telegram_bot import requested_day
        today = datetime(2027, 1, 1).date()
        for command in ("/tji 25", "/tji 2026-12-25"):
            self.assertEqual(str(requested_day(command, today)), "2026-12-25")
        self.assertEqual(str(requested_day("/tji 31", datetime(2026, 3, 1).date())), "2026-01-31")
        for cmd in ("/tji", "/tji 1", "/tji 2027-01-01"):
            self.assertEqual(requested_day(cmd, today), today)
        for value in ("0", "32", "2026-02-29", "2027-01-02", "../state"):
            with self.assertRaises(ValueError):
                requested_day("/tji " + value, today)

    @patch("messaging.telegram_bot.build")
    @patch("processors.telegram_sources.generate", return_value="saved edition")
    @patch("messaging.telegram_bot.record_edition")
    def test_dated_route(self, record, generate, build):
        with tempfile.TemporaryDirectory() as folder:
            send = Mock()
            bot = Bot(Path(folder), send)
            bot.state["owner"] = 123
            bot.handle({"update_id": 1, "message":{"chat":{"type":"private", "id":123},
                "from":{"id":123}, "text":"/tji 25",
                "date":datetime(2026,12,31,0,1,tzinfo=IST).timestamp()}})
            build.assert_not_called()
            self.assertEqual(generate.call_args.args[0], "2026-12-25")
            send.assert_called_with(123, "saved edition")
            record.assert_called_once_with(Path(folder), "2026-12-25")

    @patch("processors.telegram_archive.get")
    def test_archive_checks_posting_time_not_modified_time(self, get):
        from processors.telegram_archive import archive_fallback
        import json
        job = {"@type":"JobPosting", "title":"Software Engineer Intern", "datePosted":"2026-12-24T19:00:00Z",
               "hiringOrganization":{"name":"Example"}, "jobLocation":{"address":{"addressLocality":"Hyderabad"}}}
        def page():
            return '<script type="application/ld+json">' + json.dumps(job) + '</script>'
        index = "<urlset><url><loc>https://talentacq.tech/job/example</loc><lastmod>2026-12-25</lastmod></url></urlset>"
        get.side_effect = [index, page()]
        self.assertEqual(archive_fallback("2026-12-25")("internships", set())["company"], "Example")
        job["datePosted"] = "2026-12-25T19:00:00Z"
        get.side_effect = [index, page()]
        self.assertIsNone(archive_fallback("2026-12-25")("internships", set()))


class GeneralTipTests(unittest.TestCase):
    def test_same_tip_independent_of_content_and_distinct_for_a_month(self):
        from processors.telegram_edition import ALIASES, pro_tip, render
        import os
        self.assertEqual(len({pro_tip(n) for n in range(911, 943)}), 32)
        with tempfile.TemporaryDirectory() as root, patch.dict(os.environ, TINYURL_API_KEY=""):
            for label in ("FirstEmployer", "SecondEmployer"):
                content = {k:dict(company=label, skills=[label], title=label,
                                  url="https://example.org/"+k) for k in ALIASES}
                body = render("2026-12-31", content, Path(root))
                tip = body.split("*PRO TIP:*")[1].split("*UPSKILL:*")[0].strip()
                self.assertEqual(tip, pro_tip(911))
                self.assertNotIn(label, tip)

    @patch("processors.telegram_edition.shorten")
    def test_cached_legacy_links_are_replaced(self, shorten):
        import os
        from processors.telegram_edition import ALIASES, save, render
        shorten.side_effect = lambda url, alias, token: "https://tinyurl.com/" + alias
        with tempfile.TemporaryDirectory() as root, patch.dict(os.environ, TINYURL_API_KEY="test"):
            content = {k:dict(title=k, url="https://example.org/"+k) for k in ALIASES}
            save(Path(root)/"2026-12-31.links.json", {
                content[k]["url"]:f"https://tinyurl.com/{alias}-tji-655" for k, alias in ALIASES.items()})
            body = render("2026-12-31", content, Path(root))
            self.assertTrue(body.startswith("*#TJI 911*"))
            self.assertEqual(body.count("-tji-911"), 4)
            self.assertNotIn("-tji-655", body)
