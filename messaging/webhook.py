"""Queue the previous IST calendar day's full TJI run on inbound WhatsApp text."""
from collections import deque
from datetime import datetime, timedelta
import logging
import os
from pathlib import Path
from threading import Lock, Thread

from twilio.rest import Client
from processors.prepare_on_demand import build
from processors.freshness import check
from dotenv import load_dotenv
from flask import Flask, Response, abort, request
from twilio.request_validator import RequestValidator
from twilio.twiml.messaging_response import MessagingResponse

from processors.dates import IST

ROOT = Path(__file__).resolve().parents[1]


def yesterday(now=None):
    return ((now or datetime.now(IST)).astimezone(IST).date() - timedelta(days=1)).isoformat()


def deliver(config, day, sender, receiver):
    client = Client(config["TWILIO_ACCOUNT_SID"], config["TWILIO_AUTH_TOKEN"])
    try:
        body = build(day)
    except SystemExit:
        body = f"No fresh TJI selections were available for {day} IST."
    except Exception as exc:
        logging.error("TJI failed: %s", type(exc).__name__)
        body = f"TJI could not finish the {day} IST edition. Please try again later."
    else:
        client.messages.create(from_=receiver, to=sender, body=body)
        check(ROOT / ".ondemand/data", record=True)
        return
    client.messages.create(from_=receiver, to=sender, body=body)


def create_app(config):
    lock = Lock()
    recent = deque(maxlen=512)
    busy = False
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
        nonlocal busy
        response = MessagingResponse()
        sid = request.form.get("MessageSid")
        if request.form.get("Body", "").strip() and sid:
            with lock:
                if sid not in recent:
                    recent.append(sid)
                    if busy:
                        response.message("Your TJI request is already running.")
                    else:
                        day = yesterday()
                        busy = True

                        def worker():
                            nonlocal busy
                            try:
                                deliver(config, day, sender, receiver)
                            except Exception as exc:
                                logging.error("Delivery or history failed: %s", type(exc).__name__)
                            finally:
                                with lock:
                                    busy = False

                        Thread(target=worker).start()
                        response.message(f"Preparing TJI for {day} IST. I'll send it here when ready.")
        return Response(str(response), mimetype="application/xml")

    return app


if __name__ == "__main__":
    from waitress import serve
    load_dotenv(ROOT / ".env")
    for key in ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "YOUR_VERIFIED_NUMBER",
                "TWILIO_SANDBOX_NUMBER", "TWILIO_WEBHOOK_URL", "GROQ_API_KEY", "TINYURL_API_KEY"):
        if not os.getenv(key):
            raise SystemExit("Missing setting: " + key)
    serve(create_app(os.environ), host="127.0.0.1", port=8080)
