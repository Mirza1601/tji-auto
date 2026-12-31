"""Private Telegram long polling. Run with python -m messaging.telegram_bot."""
from datetime import date, datetime, timedelta
import json
import os
from pathlib import Path
import secrets
import time

from dotenv import load_dotenv, dotenv_values
import requests

from processors.dates import IST
from processors.telegram_sources import MissingSources, edition_path
from processors.freshness import keys
from processors.prepare_on_demand import ROOT, build

BASE = ROOT / ".ondemand" / "telegram"


HELP = "Send /tji for today, /tji 25 for the most recent 25th, or /tji YYYY-MM-DD for a date through today in India. Use /daily on or /daily off for 1 PM IST delivery."


def requested_day(command, today):
    args = command.split(maxsplit=1)
    if len(args) == 1:
        return today
    value = args[1]
    if value.isdecimal() and len(value) <= 2:
        number = int(value)
        month = today.replace(day=1)
        for _ in range(3):
            candidate = month + timedelta(days=number - 1)
            if candidate.month == month.month and candidate <= today:
                return candidate
            month = (month - timedelta(days=1)).replace(day=1)
    elif len(value) == 10:
        candidate = date.fromisoformat(value)
        if value == candidate.isoformat() and candidate <= today:
            return candidate
    raise ValueError("Expected a past date")


def api(token, method, **payload):
    try:
        response = requests.post(f"https://api.telegram.org/bot{token}/{method}",
                                 json=payload, timeout=(10, 45), allow_redirects=False)
        if response.ok:
            return response.json()["result"]
    except (requests.RequestException, KeyError, ValueError):
        pass
    # requests exceptions can include the token in the URL.
    raise RuntimeError("Telegram request failed: " + method) from None


def record_edition(base, day):
    from processors.telegram_edition import save
    path = base / "data/delivery_history.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    history = json.loads(path.read_text("utf8")) if path.exists() else {}
    content = json.loads(edition_path(base, day).read_text("utf8"))
    for name, item in content.items():
        if isinstance(item, dict):
            for key in keys(item, name in {"tech_news", "upskill_articles"}):
                history[key] = datetime.now(IST).date().isoformat()
    save(path, history)


class Bot:
    def __init__(self, base, send):
        self.base = base
        self.send = send
        self.path = base / "state.json"
        self.state = json.loads(self.path.read_text()) if self.path.exists() else {"offset": 0}
        self.code = secrets.token_hex(8) if not self.state.get("owner") else None

    def save(self):
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.state), encoding="utf8")
        tmp.replace(self.path)

    @staticmethod
    def load_settings():
        settings = dotenv_values(ROOT / ".env")
        if "TINYURL_API_KEY" in settings:
            os.environ["TINYURL_API_KEY"] = settings["TINYURL_API_KEY"] or ""

    def deliver(self, day, body, scheduled=False):
        receipt = self.send(self.state["owner"], body)
        if scheduled:
            self.state["last_scheduled"] = day
            if isinstance(receipt, dict):
                self.state["scheduled_message_id"] = receipt["message_id"]
            self.save()
            print(f"Telegram accepted scheduled edition {day}", flush=True)
        record_edition(self.base, day)

    def daily_tick(self, now):
        now = now.astimezone(IST)
        if not self.state.get("owner") or not self.state.get("daily"):
            return
        due = now.replace(hour=13, minute=0, second=0, microsecond=0)
        day = now.date().isoformat()
        if day <= self.state.get("last_scheduled", ""):
            print(f"Already sent scheduled edition {day}", flush=True)
            return
        if now < due - timedelta(minutes=20):
            return
        if now < due:
            # Prepare early without sending. Even a failed attempt can retry at 13:00.
            if self.state.get("prefetched") != day and not edition_path(self.base, day).exists():
                self.state["prefetched"] = day
                self.save()
                try:
                    self.load_settings()
                    build(day, self.base, telegram=True)
                except (Exception, SystemExit) as exc:
                    print("Preparation failed:", day, type(exc).__name__, flush=True)
            return
        if self.state.get("retry_day") == day and now.timestamp() < self.state["retry_at"]:
            return
        # Persist backoff before running so restarts cannot hammer unavailable sources.
        retry = self.state.get("retry_day") == day
        self.state.update(retry_day=day, retry_at=(now + timedelta(minutes=20)).timestamp())
        self.save()
        try:
            self.load_settings()
            body = build(day, self.base, telegram=True)
            self.deliver(day, body, scheduled=True)
        except (Exception, SystemExit) as exc:
            print("Daily edition unavailable:", day, type(exc).__name__, flush=True)
            if retry and self.state.get("delay_notice") != day and self.state.get("last_scheduled") != day:
                self.send(self.state["owner"], f"TJI for {day} is delayed. I'll keep retrying automatically today.")
                self.state["delay_notice"] = day
                self.save()
            return False
        return True

    def handle(self, update):
        if update["update_id"] < self.state["offset"]:
            return
        self.state["offset"] = update["update_id"] + 1
        self.save()
        msg = update.get("message", {})
        chat = msg.get("chat", {})
        user = msg.get("from", {}).get("id")
        if not user or chat.get("type") != "private" or chat.get("id") != user:
            return
        text = msg.get("text", "").strip()
        if self.code and text == "/start " + self.code:
            self.state["owner"] = user
            self.save()
            self.code = None
            self.send(user, "Paired. Send /tji for today's digest in India.")
            return
        if user != self.state.get("owner"):
            return
        if text in ("/start", "/help"):
            self.send(user, HELP)
        elif text in ("/daily", "/daily on", "/daily off"):
            if text != "/daily":
                self.state["daily"] = text.endswith(" on")
                self.save()
            status = "on" if self.state.get("daily") else "off"
            self.send(user, f"Daily delivery is {status}. At 1 PM IST the bot sends today's TJI. Use /daily on or /daily off.")
        elif text.split()[:1] == ["/tji"]:
            today = datetime.fromtimestamp(msg["date"], IST).date()
            try:
                target = requested_day(text, today)
            except ValueError:
                self.send(user, HELP)
                return
            day = target.isoformat()
            archived = target < today
            if archived and not edition_path(self.base, day).exists():
                self.send(user, f"Reconstructing TJI for {day} IST from dated sources. The original was not saved.")
            elif archived:
                self.send(user, f"Loading the saved selection for {day} IST. Listings may have closed.")
            else:
                self.send(user, f"Preparing TJI for {day} IST. This can take several minutes.")
            self.load_settings()
            try:
                if archived:
                    from processors.telegram_archive import archive_fallback
                    from processors.telegram_sources import generate
                    body = generate(day, self.base, archive_fallback(day))
                else:
                    body = build(day, self.base, telegram=True)
            except MissingSources as exc:
                self.send(user, f"No fresh results for {exc} on {day}. No partial edition saved. Retry /tji {day} later.")
                return
            except SystemExit:
                self.send(user, f"No new dated items found for {day}. Sources may be unavailable.")
                return
            except Exception as exc:
                print("Digest failed:", type(exc).__name__)
                self.send(user, "Digest generation failed. Check the local worker.")
                return
            self.deliver(day, body)


def main():
    load_dotenv(ROOT / ".env")
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        raise SystemExit("Set TELEGRAM_BOT_TOKEN in .env first.")
    try:
        identity = api(token, "getMe")
        webhook = api(token, "getWebhookInfo")
    except RuntimeError:
        raise SystemExit("Check the Telegram token and network connection.") from None
    if webhook.get("url"):
        raise SystemExit("This bot already has a webhook. Use a new bot.")
    base = BASE / str(identity["id"])
    base.mkdir(parents=True, exist_ok=True)

    def send(user, text):
        api(token, "sendMessage", chat_id=user, text=text,
            link_preview_options={"is_disabled": True})

    bot = Bot(base, send)
    print("Listening on @" + identity["username"], flush=True)
    if bot.code:
        print("Privately send this command to your bot: /start " + bot.code, flush=True)
    while True:
        try:
            now = datetime.now(IST)
            due = now.replace(hour=13, minute=0, second=0, microsecond=0)
            remaining = (due - now).total_seconds()
            timeout = max(1, int(remaining)) if 0 < remaining < 30 else 30
            updates = api(token, "getUpdates", offset=bot.state["offset"],
                          timeout=timeout, allowed_updates=["message"])
            for update in updates:
                bot.handle(update)
            bot.daily_tick(datetime.now(IST))
        except RuntimeError as exc:
            print("Telegram unavailable. Check connectivity and run only one worker.")
            time.sleep(10)


if __name__ == "__main__":
    import sys
    if sys.stdout is None:
        BASE.mkdir(parents=True, exist_ok=True)
        sys.stdout = (BASE / "worker.log").open("a", encoding="utf8", buffering=1)
    main()
