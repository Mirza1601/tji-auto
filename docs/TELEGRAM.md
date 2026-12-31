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

## Automatic editions

The first /tji request looks up yesterday in India. The worker reads dated news and educational RSS entries and Hyderabad job and internship listings in parallel. The board date is when Hirastra added the listing. The original scrapers retry missing categories, with alternative candidates checked against 30 days of delivery history. Missing categories cause a status reply and can be retried. Only a full four-source selection goes into the editions folder. Repeat requests use that edition. Numbering counts calendar days from 911 on 31 December 2026 (the content date in IST).

Each edition picks a general pro tip from a 32-day rotation, independent of the articles, employers and job skills. Summaries come from RSS descriptions and job skills. Groq is optional for the backup scrapers.

The bot reads TINYURL_API_KEY from .env on each command. Each selected destination can create one public link. If a requested alias is taken, the bot requests an assigned alias. Successful mappings are saved for retries. When the API is unavailable it preserves the destination and retries shortening on the next request.

## Past editions

Send /tji 2026-12-25 for a specific date or /tji 25 for the most recent 25th strictly before today in India. Plain /tji still selects yesterday. Use /help to see the commands.

For older dates the bot first loads saved selections. Otherwise it tries to reconstruct the edition from dated feeds, Hirastra and TalentAcq job postings. Reconstructed selections can differ from a past message. Listings may have closed and sources can drop older entries. A request with missing categories returns a status message. The archive command does not substitute today's listings.

## Daily Telegram delivery

Use /daily to check status, /daily on to enable daily delivery or /daily off to pause it. The paired owner can still request /tji at any time. The worker starts preparing yesterday's issue at 12:40 PM and sends it at 1 PM India time every day, including Sundays. Manual requests never cancel the scheduled delivery. Requests for older issues do not change the current issue number.

If the worker starts late, it checks for delivery until midnight IST. If the sources are incomplete, it retries after at least 20 minutes without sending a stale or partial edition. There is no backlog of old messages after an offline day. Use /tji YYYY-MM-DD for a missed day. The worker requires an online computer. On Windows, keep a single worker running. If using the scheduled task, stop that task before running a second copy manually.
