"""Prepare a private local digest without invoking the outbound pipeline."""
import os
import subprocess
import sys
from pathlib import Path
import json

from messaging.webhook import CACHE, ROOT, today
from processors.freshness import prepare, check, SELECTIONS

SCRIPTS = [
    "scrapers/demo_tech_news.py", "tests/demo_upskill.py",
    "scrapers/jobs_scraper.py", "scrapers/internship_scraper.py",
]


def publish(content, day, cache=CACHE):
    from processors.message_drafter import create_fallback_message
    sections = {key: value if isinstance(value, dict) else None for key, value in content.items()}
    mapped = dict(tech_news=sections["tech_news"], upskill=sections["upskill_articles"],
                  placement=sections["jobs"], internship=sections["internships"])
    if day != today() or not any(mapped.values()):
        raise SystemExit("No current digest")
    body = create_fallback_message(mapped, 0, "Check the posting date and eligibility before applying.")
    body = body.replace("*#TJI 0*", "*TJI | " + day + "*", 1)
    if len(body) > 1600:
        raise SystemExit("Digest exceeds WhatsApp message limit")
    tmp = cache.with_suffix(".tmp")
    tmp.write_text(json.dumps(dict(date=day, body=body)), encoding="utf8")
    tmp.replace(cache)


def main():
    day = today()
    data = CACHE.parent / "data"
    work = CACHE.parent / "work"
    for folder in (data, work):
        folder.mkdir(parents=True, exist_ok=True)
    os.chdir(work)
    env = dict(os.environ, PYTHONPATH=str(ROOT))
    prepare(data)
    for script, name in zip(SCRIPTS, SELECTIONS):
        try:
            subprocess.run([sys.executable, str(ROOT / script)], env=env, timeout=360,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            (data / (name + ".json")).unlink(missing_ok=True)
            print("Skipped failed source:", name)
    check(data)
    from processors.daily_tech_aggregator import create_daily_digest
    publish(create_daily_digest()["daily_tech_digest"]["content"], day, CACHE)
    check(data, record=True)


if __name__ == "__main__":
    main()
