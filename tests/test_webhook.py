import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree
from twilio.request_validator import RequestValidator
from messaging.webhook import create_app, today
from processors.prepare_on_demand import publish


class WebhookTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "digest.json"
        self.url = "https://example.org/whatsapp"
        self.client = create_app(dict(TWILIO_WEBHOOK_URL=self.url, TWILIO_AUTH_TOKEN="test-only",
                                      YOUR_VERIFIED_NUMBER="+1000", TWILIO_SANDBOX_NUMBER="+2000"),
                                 self.path).test_client()
        self.form = {"From":"whatsapp:+1000", "To":"whatsapp:+2000", "MessageSid":"SMtest", "Body":"hello"}

    def send(self):
        signature = RequestValidator("test-only").compute_signature(self.url, self.form)
        return self.client.post("/whatsapp", data=self.form, headers={"X-Twilio-Signature":signature})

    def test_reply(self):
        publish(dict(tech_news=dict(title="AI & data", url="https://example.org/a"),
                     jobs=None, internships=None, upskill_articles=None), today(), self.path)
        response = self.send()
        self.assertEqual(200, response.status_code)
        self.assertIn("AI & data", "".join(ElementTree.fromstring(response.data).itertext()))

    def test_old_or_missing(self):
        self.assertIn(b"not ready", self.send().data)
        self.path.write_text('{"date":"2000-01-01","body":"old"}')
        self.assertIn(b"not ready", self.send().data)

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
