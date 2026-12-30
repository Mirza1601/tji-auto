"""Explicitly enabled outbound WhatsApp delivery."""
import json
import os
from pathlib import Path

from twilio.rest import Client


def address(name):
    return "whatsapp:" + os.environ[name].removeprefix("whatsapp:")


def main():
    if os.getenv("TJI_ALLOW_SEND") != "true":
        raise SystemExit("Outbound sending disabled. Set TJI_ALLOW_SEND=true to approve.")
    path = Path(__file__).resolve().parents[1] / "data/tji_daily_message.json"
    body = json.loads(path.read_text("utf8"))["drafted_message"]
    Client(os.environ["TWILIO_ACCOUNT_SID"], os.environ["TWILIO_AUTH_TOKEN"]).messages.create(
        from_=address("TWILIO_SANDBOX_NUMBER"), to=address("YOUR_VERIFIED_NUMBER"), body=body
    )


if __name__ == "__main__":
    main()
