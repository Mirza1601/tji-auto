import json
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, patch

from processors.freshness import OUTPUTS, prepare, check


class FreshnessTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.article = self.root / "ai_selected_upskill_article.json"
        self.job = self.root / "selected_job.json"
        self.old = {"title": "Python tutorial", "url": "https://example.org/a/?utm_source=old"}
        prepare(self.root)

    def select(self):
        self.article.write_text(json.dumps({"selected_article": self.old}))

    def test_checkout_cleanup(self):
        for name in OUTPUTS:
            (self.root / (name + ".json")).write_text("stale")
        history = self.root / "upskill_articles_history.json"
        history.write_text('{"title:old":"2026-01-01"}')
        prepare(self.root)
        self.assertFalse(any((self.root / (n + ".json")).exists() for n in OUTPUTS))
        self.assertIn("title:old", json.loads(history.read_text()))

    def test_two_weeks_of_repeats(self):
        self.select()
        check(self.root)
        check(self.root, record=True)
        for day in range(14):
            prepare(self.root)
            self.article.write_text(json.dumps({"title": str(day), "url": "https://example.org/a?utm_source=" + str(day)}))
            with self.assertRaises(SystemExit):
                check(self.root)
            self.assertFalse(self.article.exists())

    def test_partial_digest(self):
        self.select()
        check(self.root, record=True)
        prepare(self.root)
        self.select()
        self.job.write_text(json.dumps({"title":"Developer", "url":"https://example.org/jobs?id=2"}))
        check(self.root)
        self.assertTrue(self.job.exists())
        self.assertFalse(self.article.exists())

    def test_expired_and_unsent(self):
        history = self.root / "delivery_history.json"
        history.write_text(json.dumps({"title:python tutorial": str(date.today() - timedelta(days=31))}))
        self.select()
        check(self.root)
        check(self.root)
        self.assertTrue(self.article.exists())

    def test_scraper_picks_alternative(self):
        with patch.dict(sys.modules, {"groq": MagicMock()}), patch("logging.FileHandler"), patch("logging.basicConfig"):
            from scrapers import upskill_scraper as scraper
        with patch.object(scraper, "UPSKILL_HISTORY_FILE", self.root / "upskill_articles_history.json"):
            scraper.add_to_upskill_history(self.old)
            changed = {"title":"New headline", "url":"https://example.org/a?utm_campaign=x"}
            fresh = {"title":"Learn SQL", "url":"https://example.org/sql"}
            self.assertEqual(scraper.filter_previously_selected([changed, fresh]), [fresh])

class DateTests(unittest.TestCase):
    def test_windows(self):
        from processors.dates import recent, posted_recently, IST
        from datetime import datetime, timezone
        now = datetime(2026, 12, 30, 5, tzinfo=IST)
        for hours in (24, 48, 168):
            edge = now.astimezone(timezone.utc) - timedelta(hours=hours)
            self.assertTrue(recent(edge, hours, now))
            self.assertFalse(recent(edge - timedelta(seconds=1), hours, now))
            self.assertFalse(recent(None, hours, now))
            self.assertFalse(recent(now + timedelta(seconds=1), hours, now))
        self.assertFalse(posted_recently("3 days ago", 48, now))
        self.assertTrue(posted_recently("23 hours ago", 24, now))
        self.assertFalse(posted_recently("Promoted", 24, now))

    def test_month(self):
        import contextlib
        import io
        from processors.freshness import SELECTIONS
        from datetime import datetime, timezone
        from processors.dates import IST
        start = date(2026, 12, 1)
        count = 0
        with TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            root = Path(tmp)
            for offset in range(30):
                day = start + timedelta(days=offset)
                scheduled = datetime(day.year, day.month, day.day, 5, tzinfo=IST).astimezone(timezone.utc)
                self.assertEqual((scheduled.hour, scheduled.minute), (23, 30))
                if scheduled.weekday() == 5:
                    continue
                prepare(root)
                for name in SELECTIONS:
                    file = root / (name + ".json")
                    file.write_text(json.dumps({"title":name, "url":"https://example.org/" + name + "?utm_source=" + str(offset)}))
                if offset:
                    with self.assertRaises(SystemExit):
                        check(root, today=day)
                    for name in SELECTIONS:
                        file = root / (name + ".json")
                        file.write_text(json.dumps({"title":name + str(offset), "url":"https://example.org/" + name + "/" + str(offset)}))
                check(root, today=day)
                check(root, record=True, today=day)
                count += 1
            self.assertEqual(count, 26)
            prepare(root)
            name = "ai_selected_article"
            (root / (name + ".json")).write_text(json.dumps({"title":name, "url":"https://example.org/" + name}))
            check(root, today=start + timedelta(days=30))
