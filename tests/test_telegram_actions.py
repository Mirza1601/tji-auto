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

    @patch("messaging.telegram_actions.datetime")
    @patch("messaging.telegram_bot.build", return_value="TJI")
    @patch("messaging.telegram_bot.Bot.load_settings")
    @patch("messaging.telegram_actions.api", return_value=[])
    def test_duplicate_trigger_uses_saved_marker(self, telegram, settings, build, clock):
        clock.now.return_value = datetime(2026, 12, 31, 13, 1, tzinfo=IST)
        import json
        state = self.base / "state.json"
        state.write_text(json.dumps(dict(self.files["state.json"], last_scheduled="2026-12-30")))
        telegram.side_effect = lambda token, method, **kw: [] if method == "getUpdates" else {"message_id": 851}
        run(self.base, Mock(), "test", False)
        self.assertEqual(json.loads(state.read_text())["scheduled_message_id"], 851)
        with tempfile.TemporaryDirectory() as tmp:
            restore(encrypt(snapshot(self.base), self.key), self.key, Path(tmp))
            run(Path(tmp), Mock(), "test", False)
        self.assertEqual([c.args[1] for c in telegram.call_args_list].count("sendMessage"), 1)
        build.assert_called_once_with("2026-12-31", self.base, telegram=True)

    @patch("messaging.telegram_actions.datetime")
    @patch("messaging.telegram_bot.build", return_value="TJI")
    @patch("messaging.telegram_bot.Bot.load_settings")
    @patch("messaging.telegram_actions.api", return_value=[])
    def test_early_worker_delivers_without_second_trigger(self, telegram, settings, build, clock):
        before = datetime(2026, 12, 31, 12, 59, 42, tzinfo=IST)
        clock.now.side_effect = [before, before, datetime(2026, 12, 31, 13, tzinfo=IST)]
        run(self.base, Mock(), "test", False)
        self.assertEqual([c.args[1] for c in telegram.call_args_list],
                         ["getUpdates", "getUpdates", "sendMessage"])
        self.assertEqual(telegram.call_args_list[1].kwargs["timeout"], 18)
        build.assert_called_once_with("2026-12-31", self.base, telegram=True)

    @patch("messaging.telegram_actions.datetime")
    @patch("messaging.telegram_bot.build", side_effect=[SystemExit(), "TJI"])
    @patch("messaging.telegram_bot.Bot.load_settings")
    @patch("messaging.telegram_actions.api", return_value=[])
    def test_scheduled_worker_recovers_without_second_event(self, telegram, settings, build, clock):
        clock.fromtimestamp.side_effect = datetime.fromtimestamp
        early = datetime(2026, 12, 31, 12, 10, tzinfo=IST)
        due = datetime(2026, 12, 31, 13, 0, 7, tzinfo=IST)
        retry = datetime(2026, 12, 31, 13, 20, 8, tzinfo=IST)
        clock.now.side_effect = [early, early, due, due, retry]
        run(self.base, Mock(), "test", False)
        self.assertEqual(build.call_count, 2)
        self.assertEqual([c.args[1] for c in telegram.call_args_list].count("sendMessage"), 1)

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

    @patch("messaging.telegram_actions.datetime")
    @patch("messaging.telegram_bot.build", return_value="TJI 912")
    @patch("messaging.telegram_bot.Bot.load_settings")
    @patch("messaging.telegram_actions.api", return_value=[])
    def test_single_0840_start_covers_noon_gap(self, telegram, settings, build, clock):
        from datetime import timedelta
        start = datetime(2027, 1, 1, 8, 40, 17, tzinfo=IST)
        due = start.replace(hour=13, minute=0, second=0)
        now = [start]
        clock.now.side_effect = lambda tz: now[0]
        sent = []

        def poll(token, method, **payload):
            if method == "getUpdates":
                now[0] += timedelta(seconds=payload["timeout"])
                return []
            sent.append((now[0], payload["text"]))
            return {"message_id": 912}

        telegram.side_effect = poll
        run(self.base, Mock(), "test", False)
        self.assertEqual(sent, [(due, "TJI 912")])
        self.assertEqual(build.call_count, 2)
        build.assert_called_with("2027-01-01", self.base, telegram=True)
