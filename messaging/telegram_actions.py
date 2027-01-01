"""One Telegram check per GitHub Actions run. Only encrypted state leaves the runner."""
import base64
import hashlib
from datetime import datetime
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import zlib

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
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


def collapse_retries(updates, owner):
    """Keep the last consecutive /tji retry so its offset covers the whole group."""
    batch = []
    previous = None
    for update in updates:
        msg = update.get("message", {})
        chat = msg.get("chat", {})
        day = None
        if (msg.get("text", "").strip() == "/tji" and chat.get("type") == "private"
                and chat.get("id") == owner and msg.get("from", {}).get("id") == owner):
            day = datetime.fromtimestamp(msg["date"], IST).date()
        if day and day == previous:
            batch[-1] = update
        else:
            batch.append(update)
        previous = day
    return batch


def decode_request(token, envelope, owner):
    raw = base64.b64decode(envelope, validate=True)
    key = hashlib.sha256(("tji-dispatch-v1:" + token).encode()).digest()
    uid, timestamp, command = json.loads(AESGCM(key).decrypt(raw[:12], raw[12:], None))
    return {"update_id": uid, "message": {"date": timestamp, "text": command,
            "chat": {"type": "private", "id": owner}, "from": {"id": owner}}}


def run(base, store, token, verify):
    def send(user, text):
        return api(token, "sendMessage", chat_id=user, text=text,
            link_preview_options={"is_disabled": True})

    bot = Bot(base, send)
    envelope = os.environ.pop("TJI_ENVELOPE", "")
    if envelope:
        update = decode_request(token, envelope, bot.state["owner"])
        bot.handle(update, acknowledged=True)
        store.commit()
        return
    if verify:
        if not api(token, "getMe").get("is_bot"):
            raise RuntimeError("Expected a Telegram bot")
        api(token, "getWebhookInfo")
        if not os.getenv("TINYURL_API_KEY"):
            raise RuntimeError("Check shortener credentials")
        print("Verified Telegram access and encrypted storage. No messages sent.")
        return

    # No inbound update means no scraping and no outgoing message.
    updates = api(token, "getUpdates", offset=bot.state["offset"],
                  timeout=0, allowed_updates=["message"], limit=20)
    for update in collapse_retries(updates, bot.state["owner"]):
        bot.handle(update)
        store.commit()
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
