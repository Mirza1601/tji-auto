"""Freshness checks for the scheduled digest. Run from the repository root."""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit

SELECTIONS = {
    "ai_selected_article": "selected_article",
    "ai_selected_upskill_article": "selected_article",
    "selected_job": "selected_job",
    "selected_internship": "selected_internship",
}
OUTPUTS = (*SELECTIONS, "daily_tech_digest", "shortened_urls_digest",
           "tji_daily_message", "filtered_jobs", "filtered_internships",
           "todays_tech_news", "upskill_articles")
STATE = {
    "tech_news_history": {}, "upskill_articles_history": {},
    "seen_jobs": [], "seen_internships": {"seen_ids": []},
    "tinyurl_run_counter": {"run_number": 1}, "delivery_history": {},
}


def prepare(root):
    for name in OUTPUTS:
        (root / (name + ".json")).unlink(missing_ok=True)
    for name, default in STATE.items():
        path = root / (name + ".json")
        value = json.loads(path.read_text("utf8")) if path.exists() and path.stat().st_size else None
        if value in (None, [], {}):
            path.write_text(json.dumps(default), encoding="utf8")
        elif not isinstance(value, type(default)):
            raise ValueError("Unexpected history format: " + name)


def keys(item, article):
    url = urlsplit((item.get("url") or "").strip())
    if url.scheme not in ("http", "https") or not url.hostname:
        return set()
    query = sorted((k, v) for k, v in parse_qsl(url.query)
                   if not k.lower().startswith("utm_") and
                   k.lower() not in {"trackingid", "refid", "position", "pagenum", "fbclid", "gclid"})
    result = {"url:" + url.hostname + url.path.rstrip("/") + "?" + urlencode(query)}
    title = " ".join((item.get("title") or "").casefold().split())
    if article and title:
        result.add("title:" + title)
    return result


def check(root, record=False, today=None):
    today = today or datetime.now(timezone(timedelta(hours=5, minutes=30))).date()
    path = root / "delivery_history.json"
    cutoff = (today - timedelta(days=30)).isoformat()
    history = {k: v for k, v in json.loads(path.read_text("utf8")).items() if v > cutoff}
    fresh = set()
    for name, wrapper in SELECTIONS.items():
        selection = root / (name + ".json")
        if not selection.exists():
            continue
        data = json.loads(selection.read_text("utf8"))
        item = data.get(wrapper, data)
        ids = keys(item, wrapper == "selected_article") if isinstance(item, dict) else set()
        if not ids or ids.intersection(history) or ids.intersection(fresh):
            print("Skipping invalid or repeated selection:", name)
            selection.unlink()
            continue
        fresh.update(ids)
    if not fresh:
        raise SystemExit("No fresh links. Skipping delivery.")
    if record:
        history.update(dict.fromkeys(fresh, today.isoformat()))
        path.write_text(json.dumps(history, indent=2), encoding="utf8")


if __name__ == "__main__":
    folder = Path("data")
    if sys.argv[1] == "prepare":
        prepare(folder)
    elif sys.argv[1] in ("check", "record"):
        check(folder, record=sys.argv[1] == "record")
    else:
        raise SystemExit("Expected prepare, check or record")
