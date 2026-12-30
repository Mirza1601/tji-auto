# Private Telegram trial

Create a new bot via https://t.me/BotFather using /newbot. Put the token in TELEGRAM_BOT_TOKEN in a private .env at the repository root. Never share the token or pairing command.

From this branch in PowerShell, with Python 3.11 or newer:

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt python-dotenv
.\.venv\Scripts\python -m messaging.telegram_bot
```

Send the full /start command printed in the terminal privately to the displayed bot. Send /tji to generate the previous calendar day's digest in India. The first successful pairing locks the bot to one user. Keep one worker running with internet access. Ctrl+C stops it. Restart with the last command.

No Twilio, inbound web server or tunnel is needed. This is a local trial. Pairing, update offset and delivery history are local under .ondemand/telegram. Keep that directory private. The bot uses Telegram long polling and handles one request at a time.

Without optional GROQ_API_KEY and TINYURL_API_KEY, results depend on the scrapers' fallback selections and use direct links. Missing or previously selected content can leave some sections empty. If using the optional services, supply your own keys and check your usage allowances.

## Newsletter format

The first /tji generates yesterday's edition in IST. Further requests for that edition reuse its selections. Numbering starts at 654 for 30 December 2026 and advances by calendar day. The internship fallback checks the date added on the Hirastra Hyderabad board. Missing sections keep their headings. The pro tip rotates locally.

To create custom links, set TINYURL_API_KEY in .env before sending /tji. The bot rereads this setting on each request. Each selected destination can create one public alias. Cached links are reused. Without credentials or when a requested alias is unavailable, the bot preserves the original link. Never assume an existing alias points to the right destination.
