# Telegram delivery on GitHub Actions

## Cloudflare webhook mode

Telegram posts to the Worker's /telegram endpoint. The Worker checks the Telegram secret and paired private chat, encrypts the command, message time and update ID, and requests a GitHub Actions run. It acknowledges GitHub acceptance immediately. Runner availability still affects delivery. Keep the dispatch token limited to Actions read/write for this repository and replace it before expiry.

Deploy cloudflare/wrangler.jsonc with Worker secrets BOT_TOKEN, OWNER_ID, HOOK_SECRET and DISPATCH_PAT. Set TJI_WEBHOOK_ENABLED to true and TJI_CLOUD_ENABLED to false before registering the webhook with the same secret and max_connections set to one. Preserve pending updates. To return to polling, delete the webhook without dropping pending messages, disable TJI_WEBHOOK_ENABLED and enable TJI_CLOUD_ENABLED. A blank manual run only verifies credentials.

## Scheduled polling mode

The bot acknowledges /tji when the scheduled worker reads it, before scraping. Consecutive /tji retries from the paired chat in one poll for the same IST day count as one request. A later poll starts a new request.

GitHub Actions checks Telegram for incoming messages on a five-minute cron schedule. GitHub may delay or skip checks, sometimes for hours. The bot only scrapes and replies to requests from the paired private chat. There is no automatic afternoon delivery. Manual workflow runs are read-only checks.

Send any ordinary text or /tji to scrape for the day the message was sent in India. Each request checks for fresh items against the 30-day history. If there are no new results in a category the bot reports it and keeps the previous complete edition. Send /saved to retrieve it. Use /tji 25 or /tji YYYY-MM-DD to load or reconstruct a past edition.

The worker reads TJI_BOT_TOKEN, TJI_SHORTENER_TOKEN and TJI_STATE_KEY from repository Actions secrets. Only the paired owner can control delivery. The tji-state branch stores a single encrypted file with the pairing, Telegram offset, daily controls, delivery history, selections and links. Keep the state key private and backed up. Do not delete this branch or rotate the key without re-encrypting the file.

Use Actions > TJI Telegram > Run workflow to test access without polling, sending or writing state. This check runs on an independent standard ARM runner so it cannot block live polling. The workflow requires write access to repository contents. Set repository variable TJI_CLOUD_ENABLED to true for live runs. Never run the local bot and the cloud poller at the same time. If migrating back, disable the cloud workflow first and restore its latest state.

GitHub disables schedules after 60 days of inactivity on a public repository. Monitor the workflow if the bot goes quiet. See https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule
