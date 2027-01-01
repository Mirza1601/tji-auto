# Telegram delivery on GitHub Actions

The bot acknowledges /tji when the scheduled worker reads it, before scraping. Consecutive /tji retries from the paired chat in one poll for the same IST day count as one request. A later poll starts a new request.

GitHub Actions checks Telegram for incoming messages on a five-minute cron schedule. GitHub may delay or skip checks, sometimes for hours. The bot only scrapes and replies to requests from the paired private chat. There is no automatic afternoon delivery. Manual workflow runs are read-only checks.

Send any ordinary text or /tji to scrape for the day the message was sent in India. Each request checks for fresh items against the 30-day history. If there are no new results in a category the bot reports it and keeps the previous complete edition. Send /saved to retrieve it. Use /tji 25 or /tji YYYY-MM-DD to load or reconstruct a past edition.

The worker reads TJI_BOT_TOKEN, TJI_SHORTENER_TOKEN and TJI_STATE_KEY from repository Actions secrets. Only the paired owner can control delivery. The tji-state branch stores a single encrypted file with the pairing, Telegram offset, daily controls, delivery history, selections and links. Keep the state key private and backed up. Do not delete this branch or rotate the key without re-encrypting the file.

Use Actions > TJI Telegram > Run workflow to test access without polling, sending or writing state. This check runs on an independent standard ARM runner so it cannot block live polling. The workflow requires write access to repository contents. Set repository variable TJI_CLOUD_ENABLED to true for live runs. Never run the local bot and the cloud poller at the same time. If migrating back, disable the cloud workflow first and restore its latest state.

GitHub disables schedules after 60 days of inactivity on a public repository. Monitor the workflow if the bot goes quiet. See https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule
