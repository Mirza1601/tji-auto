# WhatsApp on demand

Send any text to the existing Twilio WhatsApp Sandbox from your verified phone. The service acknowledges the request and starts all four scrapers for the previous calendar day in India, captured when the text arrives. It runs selection, aggregation, TinyURL and message drafting, then uses the same Twilio account and number to send the result. No scheduled refresh runs in this service. Leave TJI_ALLOW_SEND unset for the separate daily workflow.

1. Use Python 3.11 or newer. From the repository root in PowerShell run

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python -m pip install -r requirements-webhook.txt
   ```

2. Provide a public HTTPS route through a trusted reverse proxy or tunnel to http://127.0.0.1:8080/whatsapp. Preserve the form body and X-Twilio-Signature header. Only expose this endpoint.
3. Create a private .env in the repository root using these names. Keep tokens out of Git. Use the auth token of the Twilio account receiving messages. Use full international numbers with a leading plus. The URL must match Twilio exactly, without a trailing slash or query string.

   ```dotenv
   TWILIO_ACCOUNT_SID=
   TWILIO_AUTH_TOKEN=
   YOUR_VERIFIED_NUMBER=
   TWILIO_SANDBOX_NUMBER=
   TWILIO_WEBHOOK_URL=https://your-host.example/whatsapp
   TINYURL_API_KEY=
   GROQ_API_KEY=
   ```

4. Start the service and leave the computer and tunnel running.

   ```powershell
   .\.venv\Scripts\python -m messaging.webhook
   ```

5. In Twilio WhatsApp Sandbox settings set **When a message comes in** to the same public URL using POST. Save it and join the sandbox from your configured phone. Send any text such as TJI. Twilio account messaging rates may apply. No test message is sent by setup.

Processing may take several minutes. This rebuilds yesterday from listings still visible now, so it may differ from an earlier edition. Relative publication times are estimates. Missing categories are omitted. No fresh results or a processing failure produces a status message. The 30-day repeat filter applies to subsequent requests too. The worker ignores duplicate Twilio message IDs in memory and accepts one run at a time. Run one instance per checkout. Temporary files and history live in .ondemand/. Twilio acceptance does not guarantee delivery.

Offline verification

```powershell
.\.venv\Scripts\python -m unittest tests.test_freshness tests.test_webhook
```
