"""One Telegram check per GitHub Actions run. Only encrypted state leaves the runner."""
import base64
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import zlib
import time

from cryptography.fernet import Fernet
import requests

from messaging.telegram_bot import Bot, api
from processors.dates import IST

BRANCH = "tji-state"
FILE = "telegram.enc"
ALLOWED = re.compile(r"state\.json|data/delivery_history\.json|(?:editions/\d{4}-\d\d-\d\d|\d{4}-\d\d-\d\d\.links)\.json")


def snapshot(base):
    files = {}
    for path in base.rglob("*.json"):
        name = path.relative_to(base).as_posix()
        if ALLOWED.fullmatch(name) and not path.is_symlink():
            files[name] = json.loads(path.read_text("utf8"))
    if not files.get("state.json", {}).get("owner"):
        raise ValueError("Missing paired owner")
    return files


def encrypt(files, key):
    raw = json.dumps(files, sort_keys=True, separators=(",", ":")).encode()
    return Fernet(key).encrypt(zlib.compress(raw))


def restore(blob, key, base):
    files = json.loads(zlib.decompress(Fernet(key).decrypt(blob)))
    if not files.get("state.json", {}).get("owner"):
        raise ValueError("Refusing to start an unpaired bot")
    for name, value in files.items():
        if not ALLOWED.fullmatch(name):
            raise ValueError("Unrecognized state file")
        path = base / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value), encoding="utf8")
    return files


class Store:
    def __init__(self, repo, token, key, base):
        self.url = f"https://api.github.com/repos/{repo}/contents/{FILE}"
        self.session = requests.Session()
        self.session.headers["Authorization"] = "Bearer " + token
        self.base, self.key = base, key
        response = self.session.get(self.url, params={"ref": BRANCH}, timeout=20)
        response.raise_for_status()
        record = response.json()
        self.sha = record["sha"]
        self.files = restore(base64.b64decode(record["content"]), key, base)

    def commit(self):
        files = snapshot(self.base)
        if self.files == files:
            return
        body = {"branch": BRANCH, "sha": self.sha, "message": "Checkpoint encrypted TJI state",
                "content": base64.b64encode(encrypt(files, self.key)).decode()}
        response = self.session.put(self.url, json=body, timeout=30)
        response.raise_for_status()
        self.sha = response.json()["content"]["sha"]
        self.files = files


def run(base, store, token, verify):
    def send(user, text):
        return api(token, "sendMessage", chat_id=user, text=text,
            link_preview_options={"is_disabled": True})

    bot = Bot(base, send)
    if verify:
        if not api(token, "getMe").get("is_bot") or api(token, "getWebhookInfo").get("url"):
            raise RuntimeError("Expected a Telegram bot without a webhook")
        if not bot.state.get("daily") or not os.getenv("TINYURL_API_KEY"):
            raise RuntimeError("Check daily settings and credentials")
        print("Verified Telegram access, daily settings and encrypted storage. No messages sent.")
        return

    # A scheduled runner can wait through preparation and the first retry.
    # Long polling lets the owner pause delivery or request an issue while waiting.
    timeout = 0
    while True:
        try:
            try:
                updates = api(token, "getUpdates", offset=bot.state["offset"],
                              timeout=timeout, allowed_updates=["message"], limit=20)
            except RuntimeError:
                # A polling outage should not suppress a due delivery.
                print("Telegram polling unavailable. Retrying automatically.", flush=True)
                time.sleep(5)
                updates = []
            for update in updates:
                bot.handle(update)
                store.commit()
        finally:
            try:
                checked_at = datetime.now(IST)
                result = bot.daily_tick(checked_at)
            finally:
                store.commit()
        due = checked_at.replace(hour=13, minute=0, second=0, microsecond=0)
        day = checked_at.date().isoformat()
        if not bot.state.get("daily") or day <= bot.state.get("last_scheduled", ""):
            break
        if checked_at < due - timedelta(minutes=50):
            break
        if checked_at >= due:
            retry_at = datetime.fromtimestamp(bot.state["retry_at"], IST)
            if retry_at > due + timedelta(minutes=30):
                if result is False:
                    raise RuntimeError("Delivery failed. Scheduled checks will retry.")
                break
            deadline = retry_at
        else:
            deadline = due
        remaining = (deadline - datetime.now(IST)).total_seconds()
        timeout = min(30, max(0, int(remaining + 0.99)))
    print("Telegram check completed.")


def main():
    token = os.environ.pop("TELEGRAM_BOT_TOKEN")
    with TemporaryDirectory() as folder:
        base = Path(folder)
        store = Store(os.environ["GITHUB_REPOSITORY"], os.environ.pop("TJI_GITHUB_TOKEN"),
                      os.environ.pop("TJI_STATE_KEY"), base)
        run(base, store, token, os.environ.get("GITHUB_EVENT_NAME") != "schedule")


if __name__ == "__main__":
    main()
