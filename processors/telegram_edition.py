"""Render a single numbered Telegram edition with stable links across retries."""
from datetime import date
import json
import os
from urllib.parse import urlsplit

from bs4 import BeautifulSoup
import requests

from processors.freshness import keys

ALIASES = {"tech_news": "tech-news", "internships": "internship",
           "jobs": "placement-update", "upskill_articles": "upskill"}
TIPS = [
    "Before you fix a bug, write the smallest test that reproduces it. Run it before and after the change so you know exactly what the fix covers.",
    "When a feature feels too large, write down one input and its expected output. Build that path first, then add one edge case at a time.",
    "Turn a project into an interview story. Describe the problem, one trade-off you made and how you measured the result.",
    "When reviewing a pull request, trace one real input through the changed code. Check what happens if the input is empty or a service times out.",
    "Before optimizing a slow program, record its runtime on a fixed input. Change one thing and repeat the measurement.",
    "For each job application, choose one requirement and link to a project that demonstrates it. Point the reviewer to the exact feature you built.",
    "After finishing a tutorial, close it and rebuild one small feature from memory. Note where you got stuck and review just those steps."
]


def internship(day, history):
    response = requests.get("https://hirastra.com/internships-in-hyderabad", timeout=15)
    response.raise_for_status()
    for row in BeautifulSoup(response.content, "html.parser").select("li.row"):
        stamp, title, company, place = [row.select_one(s) for s in
            ("time[datetime]", "h2", ".row__company", ".row__place")]
        if not all((stamp, title, company, place)) or stamp["datetime"] != day:
            continue
        if "Hyderabad" not in place.get_text() or "intern" not in title.get_text().lower():
            continue
        for link in row.select('a[href^="https://"]'):
            host = urlsplit(link["href"]).hostname
            if not host or host in {"wa.me", "api.whatsapp.com"}:
                continue
            item = dict(title=title.get_text(strip=True), company=company.get_text(strip=True),
                        url=link["href"], location="Hyderabad")
            if not keys(item, False).intersection(history):
                return item
            break


def clean_url(url):
    parts = urlsplit(url)
    if (parts.hostname or "").endswith(".linkedin.com") and parts.path.startswith("/jobs/view/"):
        return parts._replace(query="", fragment="").geturl()
    return url


def save(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data), encoding="utf8")
    tmp.replace(path)


def shorten(url, alias, token):
    response = requests.post("https://api.tinyurl.com/create", timeout=20,
        headers={"Authorization": "Bearer " + token},
        json={"url": url, "domain": "tinyurl.com", "alias": alias})
    response.raise_for_status()
    data = response.json()["data"]
    short = data["tiny_url"]
    if short != "https://tinyurl.com/" + alias or data.get("url", url) != url:
        raise ValueError("Unexpected TinyURL mapping")
    return short


def render(day, content, base):
    number = 654 + (date.fromisoformat(day) - date(2026, 12, 30)).days
    path = base / (day + ".links.json")
    links = json.loads(path.read_text("utf8")) if path.exists() else {}
    token = os.getenv("TINYURL_API_KEY")
    sections = [f"*#TJI {number}*"]
    for category, heading, label in [
        ("tech_news", "TECH NEWS", "Read more at:"),
        ("internships", "INTERNSHIP UPDATE", "Apply now at:"),
        ("jobs", "PLACEMENT UPDATE", "Apply now at:"),
        ("upskill_articles", "UPSKILL", "")]:
        if category == "upskill_articles":
            sections.append("*PRO TIP:*\n\n" + TIPS[number % len(TIPS)])
        item = content.get(category)
        header = "*" + heading + ":*\n\n"
        if not isinstance(item, dict) or not item.get("url"):
            sections.append(header + f"No verified item for {day}.")
            continue
        url = clean_url(item["url"])
        alias = f"{ALIASES[category]}-tji-{number}"
        if token and url not in links:
            try:
                links[url] = shorten(url, alias, token)
                save(path, links)
            except (requests.RequestException, ValueError, KeyError, TypeError):
                print("TinyURL unavailable for", category, flush=True)
        title = " ".join(item["title"].split())[:320]
        if category in ("jobs", "internships"):
            company = item.get("company")
            location = item.get("location")
            title = (f"{company} is hiring for the {title} role" if company else title)
            title += (" in " + location if location else "") + "."
        if item.get("summary") and category != "upskill_articles":
            title = title.rstrip(".") + ". " + " ".join(item["summary"].split())[:250]
        sections.append(header + title + "\n" + (label + "\n" if label else "") + links.get(url, url))
    return "\n\n".join(sections)
