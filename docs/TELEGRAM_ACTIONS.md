# Telegram delivery on GitHub Actions

The default branch runs a short worker every ten minutes, with extra checks at 12:10 PM, 12:40 PM and 1 PM IST. A worker starting between 12:10 PM and 1 PM IST keeps polling until delivery time. Manual requests do not cancel automatic delivery. Only Telegram acceptance records a scheduled send. GitHub may delay or drop scheduled runs. The next successful check can deliver until midnight IST. Commands are polled, so allow about ten minutes plus queue time for replies. Daily delivery uses today's date in India and keeps the same five sections and issue numbers. Use /daily, /daily on, /daily off and /tji as before.

The worker reads TJI_BOT_TOKEN, TJI_SHORTENER_TOKEN and TJI_STATE_KEY from repository Actions secrets. Only the paired owner can control delivery. The tji-state branch stores a single encrypted file with the pairing, Telegram offset, daily controls, delivery history, selections and links. Keep the state key private and backed up. Do not delete this branch or rotate the key without re-encrypting the file.

Use Actions > TJI Telegram > Run workflow to test access without polling, sending or writing state. This check runs on an independent standard ARM runner so it cannot block live polling. The workflow requires write access to repository contents. Set repository variable TJI_CLOUD_ENABLED to true for live runs. Never run the local bot and the cloud poller at the same time. If migrating back, disable the cloud workflow first and restore its latest state.

GitHub disables schedules after 60 days of inactivity on a public repository. Monitor the workflow if the bot goes quiet. See https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule

Only schedule events can deliver messages. A manual run checks credentials and storage without sending anything. If the 1 PM attempt fails, an active worker stays available through 1:20 PM. After a second failed attempt the bot tries to notify its owner once, then keeps retrying on eligible checks through the day. Alerts require a running GitHub job and working Telegram access.
