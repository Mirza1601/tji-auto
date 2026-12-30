import json
import tempfile
import unittest
from datetime import datetime, timezone
from unittest.mock import patch
from pathlib import Path
from processors.dates import recent, posted_recently
from processors.prepare_on_demand import build, SOURCES
from messaging.webhook import create_app, yesterday, deliver
from twilio.request_validator import RequestValidator


class WebhookTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)
        self.url = "https://example.org/whatsapp"
        self.config = dict(TWILIO_ACCOUNT_SID="test", TWILIO_WEBHOOK_URL=self.url, TWILIO_AUTH_TOKEN="test-only",
                                      YOUR_VERIFIED_NUMBER="+1000", TWILIO_SANDBOX_NUMBER="+2000")
        self.client = create_app(self.config).test_client()
        self.form = {"From":"whatsapp:+1000", "To":"whatsapp:+2000", "MessageSid":"SMtest", "Body":"hello"}

    def send(self):
        signature = RequestValidator("test-only").compute_signature(self.url, self.form)
        return self.client.post("/whatsapp", data=self.form, headers={"X-Twilio-Signature":signature})

    @patch("messaging.webhook.Thread")
    def test_reply(self, thread):
        self.assertIn(b"Preparing TJI", self.send().data)
        self.assertNotIn(b"<Message", self.send().data)
        thread.return_value.start.assert_called_once()
        with patch("messaging.webhook.deliver") as send:
            thread.call_args.kwargs["target"]()
            send.assert_called_once_with(self.config, yesterday(), "whatsapp:+1000", "whatsapp:+2000")

    def test_ist(self):
        now = datetime(2026, 12, 31, 18, 30, tzinfo=timezone.utc)
        self.assertEqual(yesterday(now), "2026-12-31")
        with patch.dict("os.environ", TJI_EDITION_DATE=yesterday(now)):
            self.assertTrue(recent(now.replace(minute=29), 48))
            self.assertFalse(recent(now, 48))
            self.assertFalse(posted_recently("today", 48, now))
            self.assertTrue(posted_recently("2026-12-31", 24, now))
            self.assertFalse(posted_recently("2026-12-30", 48, now))

    def test_pipeline(self):
        def stage(args, **options):
            self.assertEqual(options["env"]["TJI_EDITION_DATE"], "2026-12-29")
            self.assertNotIn("TWILIO_AUTH_TOKEN", options["env"])
            name = Path(args[-1]).stem
            outputs = {Path(k).stem:v for k,v in SOURCES.items()}
            outputs.update(daily_tech_aggregator="daily_tech_digest", tinyurl_shortener="shortened_urls_digest",
                           message_drafter="tji_daily_message")
            data = dict(title=name, url="https://example.org/" + name, drafted_message="digest")
            (self.path / "data" / (outputs[name]+".json")).write_text(json.dumps(data))
        with patch("processors.prepare_on_demand.subprocess.run", side_effect=stage) as run:
            self.assertIn("digest", build("2026-12-29", self.path))
            self.assertEqual(run.call_count, 7)

    @patch("messaging.webhook.Client")
    def test_delivery(self, client):
        with patch("messaging.webhook.build", return_value="digest"), patch("messaging.webhook.check") as record:
            deliver(self.config, yesterday(), "recipient", "sandbox")
            client.return_value.messages.create.assert_called_once_with(from_="sandbox", to="recipient", body="digest")
            record.assert_called_once()

    def test_untrusted(self):
        self.assertEqual(self.client.post("/whatsapp", data=self.form).status_code, 403)
        for field in ("From", "To"):
            with self.subTest(field=field):
                original = self.form[field]
                self.form[field] = "whatsapp:+9999"
                self.assertEqual(self.send().status_code, 403)
                self.form[field] = original

    def test_empty(self):
        self.form["Body"] = ""
        self.assertNotIn(b"<Message", self.send().data)
