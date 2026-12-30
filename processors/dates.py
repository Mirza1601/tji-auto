"""Use IST for newsletter days and elapsed time for publication windows."""
import os
import re
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))


def recent(value, hours, now=None):
    if not value:
        return False
    if value.tzinfo is None:
        value = value.astimezone()  # Scrapers use local time for relative dates.
    if day := os.getenv("TJI_EDITION_DATE"):
        return value.astimezone(IST).date().isoformat() == day
    age = (now or datetime.now(timezone.utc)) - value
    return timedelta() <= age <= timedelta(hours=hours)


def posting_text(card, fallback=""):
    stamp = card.select_one("time")
    if stamp:
        if os.getenv("TJI_EDITION_DATE") and stamp.get("datetime"):
            return stamp["datetime"]
        label = stamp.get_text(" ", strip=True)
        if re.fullmatch(r"\d+\s*(?:minutes?|hours?|days?) ago", label, re.I):
            return label
        return stamp.get("datetime") or label or fallback
    return fallback


def posted_recently(label, hours, now=None):
    now = now or datetime.now(IST)
    text = (label or "").lower().strip().removeprefix("posted ").strip()
    if text in {"just now", "today", "few hours ago"}:
        return recent(now, hours, now)
    if text == "yesterday":
        text = "1 day ago"
    match = re.fullmatch(r"(\d+)\s*(second|minute|hour|day|week)s? ago", text)
    if match:
        return recent(now - timedelta(**{match[2] + "s": int(match[1])}), hours, now)
    try:
        stamp = datetime.fromisoformat(text.upper().replace("Z", "+00:00"))
    except ValueError:
        return False
    return recent(stamp if stamp.tzinfo else stamp.replace(tzinfo=IST), hours, now)
