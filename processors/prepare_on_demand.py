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
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=360, check=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

    if telegram:
        env.pop("TINYURL_API_KEY", None)
        from processors.telegram_sources import generate, usable
        from processors.freshness import SELECTIONS
        from processors.telegram_archive import archive_fallback

        dated_opening = archive_fallback(day)

        def fallback(kind, history):
            # The dated archive can cover days absent from the current hiring boards.
            if kind in ("jobs", "internships"):
                match = dated_opening(kind, history)
                if match:
                    return match
            source, name, pool = {
                "tech_news": ("scrapers/demo_tech_news.py", "ai_selected_article", "todays_tech_news"),
                "upskill_articles": ("tests/demo_upskill.py", "ai_selected_upskill_article", "upskill_articles"),
                "jobs": ("scrapers/jobs_scraper.py", "selected_job", "filtered_jobs"),
                "internships": ("scrapers/internship_scraper.py", "selected_internship", "filtered_internships"),
            }[kind]
            try:
                run(source)
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
                return None
            for stem in (name, pool):
                try:
                    entries = json.loads((data / (stem + ".json")).read_text("utf8"))
                except (OSError, ValueError):
                    continue
                if isinstance(entries, dict):
                    entries = [entries.get(SELECTIONS[name], entries)]
                if isinstance(entries, list):
                    for entry in entries:
                        if usable(kind, entry, history):
                            return entry

        return generate(day, base, fallback, refresh=True)

    for script, name in SOURCES.items():
        try:
            run(script)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            (data / (name + ".json")).unlink(missing_ok=True)
            print("Skipped failed source:", name)
    check(data)
    run("processors/daily_tech_aggregator.py")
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
