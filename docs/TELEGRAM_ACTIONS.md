# Telegram delivery on GitHub Actions

The default branch runs a short worker every ten minutes, with extra runs at 07:10 and 07:30 UTC for preparation and delivery at 12:40 PM and 1 PM IST. GitHub may delay or drop scheduled runs. The next successful check can deliver until midnight IST. Commands are polled, so allow about ten minutes plus queue time for replies. Daily delivery uses yesterday's date in India and keeps the same five sections and issue numbers. Use /daily, /daily on, /daily off and /tji as before.

The worker reads TJI_BOT_TOKEN, TJI_SHORTENER_TOKEN and TJI_STATE_KEY from repository Actions secrets. Only the paired owner can control delivery. The tji-state branch stores a single encrypted file with the pairing, Telegram offset, daily controls, delivery history, selections and links. Keep the state key private and backed up. Do not delete this branch or rotate the key without re-encrypting the file.

Use Actions > TJI Telegram > Run workflow with verify_only checked to test access without polling, sending or writing state. This check runs on an independent standard ARM runner so it cannot block live polling. The workflow requires write access to repository contents. Set repository variable TJI_CLOUD_ENABLED to true for live runs. Never run the local bot and the cloud poller at the same time. If migrating back, disable the cloud workflow first and restore its latest state.

GitHub disables schedules after 60 days of inactivity on a public repository. Monitor the workflow if the bot goes quiet. See https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule
