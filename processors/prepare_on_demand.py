"""Run one requested IST edition. Only the webhook handles Twilio credentials."""
import json
import os
import subprocess
import sys
from datetime import date
from pathlib import Path

from processors.freshness import prepare, check

ROOT = Path(__file__).resolve().parents[1]
SOURCES = {
    "scrapers/demo_tech_news.py": "ai_selected_article",
    "tests/demo_upskill.py": "ai_selected_upskill_article",
    "scrapers/jobs_scraper.py": "selected_job",
    "scrapers/internship_scraper.py": "selected_internship",
}


def build(day, base=ROOT / ".ondemand", telegram=False):
    date.fromisoformat(day)
    work, data = base / "work", base / "data"
    for folder in (work, data):
        folder.mkdir(parents=True, exist_ok=True)
    prepare(data)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("TWILIO_", "TELEGRAM_"))
           and k not in {"YOUR_VERIFIED_NUMBER", "TJI_ALLOW_SEND", "GITHUB_ACTIONS", "TJI_ENVIRONMENT"}}
    env.update(PYTHONPATH=str(ROOT), PYTHONUTF8="1", TJI_EDITION_DATE=day)

    def run(script):
        subprocess.run([sys.executable, str(ROOT / script)], cwd=work, env=env,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=360, check=True)

    for script, name in SOURCES.items():
        try:
            run(script)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            (data / (name + ".json")).unlink(missing_ok=True)
            print("Skipped failed source:", name)
    check(data)
    run("processors/daily_tech_aggregator.py")
    digest = json.loads((data / "daily_tech_digest.json").read_text("utf8"))
    if telegram and not os.getenv("TINYURL_API_KEY"):
        sections = [f"TJI | {day} IST"]
        for name, item in digest["daily_tech_digest"]["content"].items():
            if isinstance(item, dict) and item.get("url"):
                title = item.get("title", "")[:240]
                company = item.get("company")
                if company:
                    title += " at " + company[:100]
                sections.append(f"{name.replace('_', ' ').upper()}\n{title}\n{item['url']}")
        if len(sections) == 1:
            raise SystemExit("No usable selections")
        return "\n\n".join(sections)
    for stage, output in [
                          ("tinyurl_shortener", "shortened_urls_digest"),
                          ("message_drafter", "tji_daily_message")]:
        run("processors/" + stage + ".py")
        result = json.loads((data / (output + ".json")).read_text("utf8"))
        if not result:
            raise ValueError("Empty output: " + stage)
    message = result["drafted_message"].strip()
    body = f"*TJI | {day} IST*\n\n{message}"
    if not message or len(body) > (4096 if telegram else 1600):
        raise ValueError("Invalid WhatsApp message length")
    return body
