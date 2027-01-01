"""Cloud checks never reach Telegram, TinyURL or GitHub."""
import base64
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch

from cryptography.fernet import Fernet, InvalidToken
from messaging.telegram_actions import Store, encrypt, restore, run, snapshot
from processors.dates import IST


class ActionTests(unittest.TestCase):
    @patch("messaging.telegram_bot.record_edition")
    @patch("messaging.telegram_bot.Bot.load_settings")
    @patch("messaging.telegram_bot.build", return_value="digest")
    @patch("messaging.telegram_actions.api")
    def test_worker_request_does_not_poll_or_ack_twice(self, telegram, build, settings, record):
        import hashlib
        import os
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        from cryptography.exceptions import InvalidTag
        iv = os.urandom(12)
        cipher = AESGCM(hashlib.sha256(b"tji-dispatch-v1:test").digest())
        raw = iv + cipher.encrypt(iv, b'[10,1798786800,"/tji"]', None)
        for token in ("wrong", "test", "test"):
            with patch.dict(os.environ, TJI_ENVELOPE=base64.b64encode(raw).decode()):
                if token == "wrong":
                    with self.assertRaises(InvalidTag):
                        run(self.base, Mock(), token, True)
                else:
                    run(self.base, Mock(), token, True)
        build.assert_called_once()
        telegram.assert_called_once_with("test", "sendMessage", chat_id=42, text="digest",
                                         link_preview_options={"is_disabled": True})

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.key = Fernet.generate_key()
        self.files = {"state.json": {"owner": 42, "offset": 10, "daily": True},
                      "data/delivery_history.json": {}, "editions/2026-12-31.json": {},
                      "2026-12-31.links.json": {}}
        self.blob = encrypt(self.files, self.key)
        restore(self.blob, self.key, self.base)

    def test_encrypted_allowlist(self):
        (self.base / "debug.json").write_text("sensitive")
        self.assertEqual(snapshot(self.base), self.files)
        with self.assertRaises(InvalidToken):
            restore(self.blob, Fernet.generate_key(), self.base)
        with self.assertRaises(ValueError):
            restore(encrypt(dict(self.files, **{"../bad": {}}), self.key), self.key, self.base)

    @patch("messaging.telegram_actions.requests.Session")
    def test_unchanged_check_no_commit(self, session):
        api = session.return_value
        api.get.return_value.json.return_value = {"content":base64.b64encode(self.blob), "sha":"old"}
        store = Store("example/test", "test", self.key, self.base)
        store.commit()
        api.put.assert_not_called()
        (self.base / "state.json").write_text('{"owner":42,"offset":11,"daily":true}')
        api.put.return_value.json.return_value = {"content":{"sha":"new"}}
        store.commit()
        self.assertEqual(api.put.call_args.kwargs["json"]["sha"], "old")
        self.assertEqual(store.sha, "new")

    @patch.dict("os.environ", TINYURL_API_KEY="test")
    @patch("messaging.telegram_actions.api", side_effect=[{"is_bot": True}, {}])
    def test_smoke_test_never_polls_or_sends(self, telegram):
        store = Mock()
        run(self.base, store, "test", True)
        self.assertEqual([c.args[1] for c in telegram.call_args_list], ["getMe", "getWebhookInfo"])
        store.commit.assert_not_called()

    @patch("messaging.telegram_actions.run")
    @patch("messaging.telegram_actions.Store")
    def test_only_schedule_can_deliver(self, store, worker):
        from messaging.telegram_actions import main
        for event in ("workflow_dispatch", "push", "schedule"):
            with patch.dict("os.environ", GITHUB_EVENT_NAME=event, VERIFY_ONLY="false",
                            GITHUB_REPOSITORY="example/test", TJI_GITHUB_TOKEN="test",
                            TELEGRAM_BOT_TOKEN="test", TJI_STATE_KEY="test"):
                main()
                self.assertEqual(worker.call_args.args[-1], event != "schedule")

    @patch("messaging.telegram_actions.api", return_value=[])
    @patch("messaging.telegram_bot.build")
    def test_idle_poll_does_not_scrape_or_deliver_even_with_old_daily_flag(self, build, telegram):
        store = Mock()
        run(self.base, store, "test", False)
        build.assert_not_called()
        telegram.assert_called_once_with("test", "getUpdates", offset=10,
                                         timeout=0, allowed_updates=["message"], limit=20)
        store.commit.assert_not_called()

    @patch("messaging.telegram_bot.record_edition")
    @patch("messaging.telegram_bot.Bot.load_settings")
    @patch("messaging.telegram_bot.build", return_value="digest")
    @patch("messaging.telegram_actions.api")
    def test_tji_acknowledged_before_scraping(self, telegram, build, settings, record):
        update = {"update_id": 12, "message": {"chat": {"type": "private", "id": 42},
                  "from": {"id": 42}, "text": "/tji",
                  "date": datetime(2027, 1, 1, 14, tzinfo=IST).timestamp()}}
        retries = [dict(update, update_id=i) for i in (10, 11, 12)]
        telegram.side_effect = [retries, {}, {}]
        events = Mock()
        events.attach_mock(telegram, "telegram")
        events.attach_mock(build, "build")
        run(self.base, Mock(), "test", False)
        self.assertEqual([c[0] for c in events.mock_calls], ["telegram", "telegram", "build", "telegram"])
        ack = telegram.call_args_list[1]
        self.assertEqual(ack.args[1], "sendMessage")
        self.assertEqual(ack.kwargs["chat_id"], 42)
        self.assertIn("Request received", ack.kwargs["text"])
        self.assertIn("2027-01-01 IST", ack.kwargs["text"])
        self.assertEqual(telegram.call_args.kwargs["text"], "digest")
        self.assertEqual(snapshot(self.base)["state.json"]["offset"], 13)

    def test_preserve_distinct_requests_in_backlog(self):
        from messaging.telegram_actions import collapse_retries
        def request(day, text="/tji", user=42):
            return {"message": {"chat": {"type": "private", "id": user},
                    "from": {"id": user}, "text": text,
                    "date": datetime(2027, 1, day, tzinfo=IST).timestamp()}}
        batch = [request(1), request(2), request(2, "/saved"), request(2),
                 request(2, user=99), request(2), request(2, "/tji 25")]
        self.assertEqual(collapse_retries(batch, 42), batch)

    @patch("messaging.telegram_bot.record_edition")
    @patch("messaging.telegram_bot.Bot.load_settings")
    @patch("messaging.telegram_bot.build", return_value="new digest")
    @patch("messaging.telegram_actions.api")
    def test_plain_text_authorized_private_message_only_once(self, telegram, build, settings, record):
        update = dict(update_id=12, message=dict(chat=dict(type="private", id=42),
            text="hello", date=datetime(2027, 1, 1, 14, tzinfo=IST).timestamp(), **{"from":{"id":42}}))
        telegram.side_effect = lambda token, method, **kw: [update] if method=="getUpdates" else {}
        for _ in range(2):
            run(self.base, Mock(), "test", False)
        build.assert_called_once_with("2027-01-01", self.base, telegram=True)
        replies = [c.kwargs["text"] for c in telegram.call_args_list if c.args[1]=="sendMessage"]
        self.assertEqual(len(replies), 2)
        self.assertEqual(replies[-1], "new digest")
