"""Render a single numbered Telegram edition with stable links across retries."""
from datetime import date
import json
import os
from urllib.parse import urlsplit

import requests

ALIASES = {"tech_news": "tech-news", "internships": "internship",
           "jobs": "placement-update", "upskill_articles": "upskill"}


BASE_DAY = date(2026, 12, 31)
BASE_NUMBER = 911

# Stable across reruns, independent of daily listings and article titles.
TIPS = (
    "Before starting a big task, write down what a finished result looks like. Then pick one step you can complete in the next 15 minutes.",
    "After learning something new, close your notes and explain it in plain language. Revisit the first point where you get stuck.",
    "Before debugging, write down what you expected and what actually happened. Find the smallest input that shows the difference.",
    "Keep a weekly record of what you built, what changed and how you measured it. Use those details when updating your resume.",
    "When you ask for feedback, point to one decision you are unsure about. A focused question makes it easier to get useful suggestions.",
    "Pick one important task before checking your inbox. Set aside a quiet block of time to give it your full attention.",
    "When comparing two solutions, test both on the same example. Include one awkward case that could change your decision.",
    "At the end of a study session, write three questions about the material. Try answering them tomorrow before opening your notes.",
    "Before sharing a project, follow its setup instructions from a clean folder. Add any missing steps while they are fresh in your mind.",
    "Practice describing a challenge in three parts. Explain the problem, the decision you made and what happened next.",
    "If a task keeps slipping, make the first step concrete. Replace a vague reminder like 'work on project' with 'draft the opening paragraph'.",
    "When reading unfamiliar code, trace one example from input to output. Sketch where the data changes along the way.",
    "Before a meeting, write the one question you need answered. At the end, confirm who will take the next step.",
    "Try solving a familiar problem a second way. Explain when each approach would be easier to maintain.",
    "Keep a short list of mistakes you have fixed. Include what tipped you off so you can recognize the pattern next time.",
    "Set a time limit for research. When it ends, write what you know and choose the smallest experiment that could resolve the remaining uncertainty.",
    "Read a draft aloud before sharing it. Split any sentence that makes you stop to work out what it means.",
    "When estimating a task, include time for checking your work. Compare the estimate with the actual time and adjust your next plan.",
    "Before adding a feature, describe one real situation where it would help. Use that situation as your first test.",
    "Review your calendar at the start of the week. Reserve time for one long-term goal before smaller commitments fill the gaps.",
    "When asking someone for help, share the goal, what you tried and the exact point where you got stuck.",
    "Practice explaining your work to someone outside your field. Replace each unfamiliar term with a concrete example.",
    "Before switching tasks, leave a short note with your next step and any open questions. It will be easier to pick up where you left off.",
    "Choose one skill to practice this week. Make a small example today and improve it at the end of the week to see what changed.",
    "When a solution works, test what happens with empty input, repeated values and unusually large inputs.",
    "Turn a recurring task into a checklist. After using it twice, remove any steps that add no value.",
    "To prepare for an interview, record a one-minute answer to a common question. Listen for places where a specific example would help.",
    "Before relying on a claim, trace it to the original source. Check the date and whether the evidence applies to your situation.",
    "When reviewing a change, first describe its purpose in one sentence. Then check whether each part contributes to that purpose.",
    "If a project feels stalled, show a rough version to one person. Ask which part they would use first and why.",
    "After completing a tutorial, change one requirement and rebuild that part without following the instructions.",
    "At the end of the day, write down one thing you finished and the first action for tomorrow. Start there in the morning.",
)


def pro_tip(number):
    return TIPS[(number - BASE_NUMBER) % len(TIPS)]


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
    return BASE_NUMBER + (date.fromisoformat(day) - BASE_DAY).days


def render(day, content, base):
    number = edition_number(day)
    path = base / (day + ".links.json")
    links = json.loads(path.read_text("utf8")) if path.exists() else {}
    token = os.getenv("TINYURL_API_KEY")
    sections = [f"*#TJI {number}*\n{date.fromisoformat(day):%d %B %Y} IST"]
    for category, heading, label in [
        ("tech_news", "TECH NEWS", "Read more at:"),
        ("internships", "INTERNSHIP UPDATE", "Apply now at:"),
        ("jobs", "PLACEMENT UPDATE", "Apply now at:"),
        ("upskill_articles", "UPSKILL", "")]:
        if category == "upskill_articles":
            sections.append("*PRO TIP:*\n\n" + pro_tip(number))
        item = content.get(category)
        header = "*" + heading + ":*\n\n"
        url = clean_url(item["url"])
        alias = f"{ALIASES[category]}-tji-{number}"
        # Never display a numbered alias left over from an earlier numbering scheme.
        prefix = f"https://tinyurl.com/{ALIASES[category]}-tji-"
        if links.get(url, "").startswith(prefix) and links[url] != "https://tinyurl.com/" + alias:
            del links[url]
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
