# WhatsApp on demand

This branch runs on your computer. It does not require GitHub Actions, TinyURL or the outbound Twilio sender. Keep scheduled sends disabled (leave TJI_ALLOW_SEND unset). Incoming WhatsApp text requests a reply. The same day's requests return the same digest. Only the configured sender and destination are accepted, with Twilio signature validation.

1. Use Python 3.11 or newer. From the repository root in PowerShell run

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python -m pip install -r requirements-webhook.txt
   ```

2. Provide a public HTTPS route through a trusted reverse proxy or tunnel to http://127.0.0.1:8080/whatsapp. Preserve the form body and X-Twilio-Signature header. Only expose this endpoint.
3. Create a private .env in the repository root using these names. Keep tokens out of Git. Use the auth token of the Twilio account receiving messages. Use full international numbers with a leading plus. The URL must match Twilio exactly, without a trailing slash or query string.

   ```dotenv
   TWILIO_AUTH_TOKEN=
   YOUR_VERIFIED_NUMBER=
   TWILIO_SANDBOX_NUMBER=
   TWILIO_WEBHOOK_URL=https://your-host.example/whatsapp
   GROQ_API_KEY=
   ```

4. Start the service and leave the computer and tunnel running.

   ```powershell
   .\.venv\Scripts\python -m messaging.webhook
   ```

5. In Twilio WhatsApp Sandbox settings set **When a message comes in** to the same public URL using POST. Save it and join the sandbox from your configured phone. Send any text such as TJI. Twilio account messaging rates may apply. No test message is sent by setup.

The first preparation may take several minutes. The service checks for a new IST date every minute, retries empty runs after 15 minutes and returns a readiness notice until a current digest exists. It uses original links and a local formatter. Private cache and selection history live in .ondemand/. History tracks prepared editions, not proof of receipt. If no sources succeed, check source availability and Groq configuration. Run one instance per checkout.

Offline verification

```powershell
.\.venv\Scripts\python -m unittest tests.test_freshness tests.test_webhook
```
