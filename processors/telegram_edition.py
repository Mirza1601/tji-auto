"""Render a single numbered Telegram edition with stable links across retries."""
from datetime import date
import json
import os
from urllib.parse import urlsplit

import requests

ALIASES = {"tech_news": "tech-news", "internships": "internship",
           "jobs": "placement-update", "upskill_articles": "upskill"}


def pro_tip(content, number):
    job, internship = content["jobs"], content["internships"]
    skills = job.get("skills") or internship.get("skills") or []
    if skills:
        focus = skills[number % len(skills)]
        employer = job.get("company") if job.get("skills") else internship.get("company")
        return (f"Before applying to {employer}, build a small demo using {focus}. "
                "Document one failure case and show how you tested the fix. Link the demo in your application.")
    title = content["upskill_articles"]["title"]
    return (f'After reading "{title}", close the article and explain one idea from memory. '
            "Then reopen the article and check what you missed.")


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
    if response.status_code in (409, 422) and "alias" in response.text.lower():
        # A public alias may already belong to a different account.
        response = requests.post("https://api.tinyurl.com/create", timeout=20,
            headers={"Authorization": "Bearer " + token},
            json={"url": url, "domain": "tinyurl.com"})
        alias = None
    response.raise_for_status()
    data = response.json()["data"]
    short = data["tiny_url"]
    if (not short.startswith("https://tinyurl.com/") or
            (alias and short != "https://tinyurl.com/" + alias) or data.get("url", url) != url):
        raise ValueError("Unexpected TinyURL mapping")
    return short


def edition_number(day):
    """Keep the edition tied to its IST calendar date across retries and restarts."""
    return 654 + (date.fromisoformat(day) - date(2026, 12, 30)).days


def render(day, content, base):
    number = edition_number(day)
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
            sections.append("*PRO TIP:*\n\n" + pro_tip(content, number))
        item = content.get(category)
        header = "*" + heading + ":*\n\n"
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
