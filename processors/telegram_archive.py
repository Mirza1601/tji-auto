"""Discover dated Hyderabad postings when the current boards have rotated."""
from datetime import datetime
import json
import re
from urllib.parse import urlsplit

from bs4 import BeautifulSoup
import requests

from processors.dates import IST
from processors.telegram_sources import get, usable

SITE = "https://www.talentacq.tech"


def local_day(value):
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return (stamp.astimezone(IST) if stamp.tzinfo else stamp).date().isoformat()


def postings(url, day):
    page = BeautifulSoup(get(url), "html.parser")
    for script in page.select('script[type="application/ld+json"]'):
        try:
            schema = json.loads(script.get_text())
        except ValueError:
            continue
        if not isinstance(schema, dict):
            continue
        for job in schema.get("@graph", [schema]):
            if not isinstance(job, dict) or job.get("@type") != "JobPosting":
                continue
            try:
                if local_day(job["datePosted"]) != day:
                    continue
                places = job["jobLocation"]
                if not isinstance(places, list):
                    places = [places]
                if not any("hyderabad" in p["address"]["addressLocality"].lower() for p in places):
                    continue
                title = job["title"]
                company = job["hiringOrganization"]["name"]
                if not company or not re.search(r"engineer|developer|software|data|technical|analyst", title, re.I):
                    continue
                intern = "INTERN" in job.get("employmentType", "") or re.search(r"\bintern(ship)?\b", title, re.I)
                if not intern and not re.search(r"\b(junior|graduate|associate|freshers?|engineer (I|1)|entry.level)\b", title, re.I):
                    continue
                desc = BeautifulSoup(job.get("description", ""), "html.parser").get_text(" ", strip=True)
                sentences = re.split(r"(?<=\.)\s+", desc)
                summary = next((s for s in sentences[1:] if 35 <= len(s) <= 220
                                and ":" not in s and s.endswith(".")), "")
                yield ("internships" if intern else "jobs"), dict(
                    title=title, company=company, location="Hyderabad", url=url, summary=summary)
            except (KeyError, AttributeError, TypeError, ValueError):
                continue


def archive_fallback(day):
    # Sitemap modification dates narrow the search. Only datePosted verifies a match.
    results = {}
    scanned = False

    def lookup(kind, history):
        nonlocal scanned
        if kind not in {"jobs", "internships"}:
            return None
        if not scanned:
            scanned = True
            try:
                index = BeautifulSoup(get(SITE + "/sitemap.xml"), "xml")
            except requests.RequestException:
                return None
            remaining = 12
            for row in index.find_all("url"):
                try:
                    path = urlsplit(row.loc.get_text(strip=True)).path
                    if not path.startswith("/job/") or local_day(row.lastmod.get_text(strip=True)) != day:
                        continue
                    if remaining == 0 or len(results) == 2:
                        break
                    remaining -= 1
                    for category, item in postings(SITE + path, day):
                        if usable(category, item, history):
                            results.setdefault(category, item)
                except (requests.RequestException, ValueError, AttributeError):
                    continue
        return results.get(kind)

    return lookup
