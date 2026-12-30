"""Serve the prebuilt digest to one verified WhatsApp sender."""
import json
import os
from datetime import datetime
from pathlib import Path
from threading import Thread
from time import sleep

from dotenv import load_dotenv
from flask import Flask, Response, abort, request
from twilio.request_validator import RequestValidator
from twilio.twiml.messaging_response import MessagingResponse

from processors.dates import IST

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".ondemand" / "digest.json"


def today():
    return datetime.now(IST).date().isoformat()


def read_digest(path):
    try:
        data = json.loads(path.read_text("utf8"))
        if data["date"] == today() and isinstance(data["body"], str):
            return data["body"].strip()
    except (OSError, KeyError, TypeError, ValueError):
        pass
    return ""


def create_app(config, path=CACHE):
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 65536
    url = config["TWILIO_WEBHOOK_URL"]
    validator = RequestValidator(config["TWILIO_AUTH_TOKEN"])
    sender = "whatsapp:" + config["YOUR_VERIFIED_NUMBER"].removeprefix("whatsapp:")
    receiver = "whatsapp:" + config["TWILIO_SANDBOX_NUMBER"].removeprefix("whatsapp:")
    if not url.startswith("https://") or not url.endswith("/whatsapp") or not config["TWILIO_AUTH_TOKEN"]:
        raise ValueError("Configure the HTTPS /whatsapp URL and Twilio auth token")

    @app.post("/whatsapp")
    def reply():
        if not validator.validate(url, request.form, request.headers.get("X-Twilio-Signature", "")):
            abort(403)
        if request.form.get("From") != sender or request.form.get("To") != receiver:
            abort(403)
        response = MessagingResponse()
        if request.form.get("Body", "").strip() and request.form.get("MessageSid"):
            body = read_digest(path) or "Today's TJI digest is not ready yet. Please try again later."
            response.message(body)
        return Response(str(response), mimetype="application/xml")

    return app


def refresh_loop():
    import subprocess
    import sys
    env = {k: v for k, v in os.environ.items() if not k.startswith("TWILIO_")
           and k not in {"YOUR_VERIFIED_NUMBER", "TJI_ALLOW_SEND"}}
    env["PYTHONUTF8"] = "1"
    while True:
        if not read_digest(CACHE):
            subprocess.run([sys.executable, "-m", "processors.prepare_on_demand"], cwd=ROOT, env=env)
        sleep(900 if not read_digest(CACHE) else 60)


if __name__ == "__main__":
    from waitress import serve
    load_dotenv(ROOT / ".env")
    app = create_app(os.environ)
    Thread(target=refresh_loop, daemon=True).start()
    serve(app, host="127.0.0.1", port=8080)
