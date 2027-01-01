"""Automatic Telegram editions. Only a complete selection can become a cached edition."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from email.utils import parsedate_to_datetime
import json
import re
from itertools import repeat
from urllib.parse import urlsplit

import requests
from bs4 import BeautifulSoup

from processors.dates import IST
from processors.freshness import keys
from processors.telegram_edition import ALIASES, save, render


class MissingSources(Exception):
    pass


def get(url):
    response = requests.get(url, timeout=12)
    response.raise_for_status()
    return response.content


def text(value, limit=260):
    return " ".join(BeautifulSoup(value or "", "html.parser").stripped_strings)[:limit].strip()


def articles(day, kind):
    feeds = (["https://techcrunch.com/feed/", "https://arstechnica.com/feed/"]
             if kind == "tech_news" else ["https://dev.to/feed/tag/tutorial", "https://stackoverflow.blog/feed/"])
    for feed in feeds:
        try:
            doc = BeautifulSoup(get(feed), "xml")
        except requests.RequestException:
            continue
        for row in doc.find_all("item"):
            try:
                stamp = parsedate_to_datetime(row.pubDate.get_text(strip=True))
                if stamp.astimezone(IST).date().isoformat() != day:
                    continue
                title = row.title.get_text(strip=True)
                url = row.link.get_text(strip=True)
                summary = text(row.description.get_text()) if row.description else ""
                if len(summary) == 260:
                    summary = summary.rsplit(" ", 1)[0] + "..."
                yield dict(title=title, url=url, summary=summary)
            except (AttributeError, ValueError, TypeError, OverflowError):
                continue


def openings(day, kind):
    page = "internships-in-hyderabad" if kind == "internships" else "it-jobs-in-hyderabad"
    doc = BeautifulSoup(get("https://hirastra.com/" + page), "html.parser")
    for row in doc.select("li.row"):
        fields = [row.select_one(s) for s in ("time[datetime]", "h2", ".row__company",
                  ".row__place", "a.btn[href]", ".row__exp")]
        if not all(fields):
            continue
        stamp, title, company, location, link, exp = fields
        title = title.get_text(strip=True)
        if stamp["datetime"] != day or "Hyderabad" not in location.get_text():
            continue
        is_intern = bool(re.search(r"\bintern(ship)?\b|co-op", title, re.I))
        if is_intern != (kind == "internships") or "freshers welcome" not in exp.get_text().lower():
            continue
        skills = [x.get_text(strip=True) for x in row.select(".row__skills li")][:4]
        yield dict(title=title, company=company.get_text(strip=True), location="Hyderabad",
                   url=link["href"], skills=skills,
                   summary=("The listing highlights " + ", ".join(skills) + ".") if skills else "")


def choose(day, kind, history):
    candidates = openings if kind in {"jobs", "internships"} else articles
    try:
        for item in candidates(day, kind):
            if usable(kind, item, history):
                return item
    except (requests.RequestException, ValueError):
        pass


def usable(kind, item, history):
    if not isinstance(item, dict) or not item.get("url") or not item.get("title"):
        return False
    parts = urlsplit(item["url"])
    if parts.scheme != "https" or not parts.hostname or parts.hostname in {"wa.me", "api.whatsapp.com"}:
        return False
    ids = keys(item, kind in {"tech_news", "upskill_articles"})
    return bool(ids) and ids.isdisjoint(history)


def edition_path(base, day):
    return base / "editions" / (day + ".json")


def generate(day, base, fallback, *, refresh=False):
    path = edition_path(base, day)
    path.parent.mkdir(parents=True, exist_ok=True)
    history_path = base / "data/delivery_history.json"
    cutoff = (date.fromisoformat(day) - timedelta(days=30)).isoformat()
    history = json.loads(history_path.read_text("utf8")) if history_path.exists() else {}
    history = {k for k, when in history.items() if when > cutoff}
    existing = json.loads(path.read_text("utf8")) if path.exists() and not refresh else {}
    content = {k:existing[k] for k in ALIASES if usable(k, existing.get(k), set())}
    missing = [k for k in ALIASES if k not in content]
    if missing:
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = pool.map(choose, repeat(day), missing, repeat(history))
            for kind, item in zip(missing, results):
                if item:
                    content[kind] = item
        for kind in missing:
            if kind not in content:
                item = fallback(kind, history)
                if usable(kind, item, history):
                    content[kind] = item
        unavailable = [k for k in ALIASES if k not in content]
        if unavailable:
            raise MissingSources(", ".join(unavailable))
        save(path, content)
    return render(day, content, base)
