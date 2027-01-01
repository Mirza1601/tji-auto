const bytes = text => new TextEncoder().encode(text);
const endpoint = "https://api.github.com/repos/Mirza1601/tji-auto/actions/workflows/telegram.yml/dispatches";

// Workflow inputs can be public. Send only an authenticated encrypted request.
export async function seal(token, payload) {
  const digest = await crypto.subtle.digest("SHA-256", bytes("tji-dispatch-v1:" + token));
  const key = await crypto.subtle.importKey("raw", digest, "AES-GCM", false, ["encrypt"]);
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const data = await crypto.subtle.encrypt({name: "AES-GCM", iv}, key, bytes(JSON.stringify(payload)));
  return btoa(String.fromCharCode(...iv, ...new Uint8Array(data)));
}

async function notify(env, text) {
  const res = await fetch("https://api.telegram.org/bot" + env.BOT_TOKEN + "/sendMessage", {
    method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify({chat_id: env.OWNER_ID, text}), signal: AbortSignal.timeout(5000)
  });
  if (!res.ok) throw new Error("Telegram unavailable");
}

export default {
  async fetch(request, env) {
    if (request.method !== "POST" || new URL(request.url).pathname !== "/telegram" ||
        !env.HOOK_SECRET || request.headers.get("X-Telegram-Bot-Api-Secret-Token") !== env.HOOK_SECRET)
      return new Response("Forbidden", {status: 403});
    const update = await request.json();
    const m = update.message;
    if (!m?.text?.trim() || m.chat?.type !== "private" || m.chat.id !== m.from?.id ||
        String(m.chat.id) !== env.OWNER_ID) return new Response("Ignored");
    const text = m.text.trim();
    // At migration Telegram can redeliver retries from the old polling backlog.
    if (text === "/tji" && env.BACKLOG_RETRIES?.split(",").includes(String(update.update_id)))
      return new Response("Grouped");
    const command = text.startsWith("/") ? text : "/tji";
    if (!/^\/(tji|saved)(?: (?:\d{1,2}|\d{4}-\d{2}-\d{2}))?$/.test(command)) {
      await notify(env, "Send /tji for today, /saved for the saved edition, or /tji YYYY-MM-DD.");
      return new Response("OK");
    }
    const envelope = await seal(env.BOT_TOKEN, [update.update_id, m.date, command]);
    let accepted = false;
    try {
      const result = await fetch(endpoint, {
        method: "POST", signal: AbortSignal.timeout(7000),
        headers: {"Authorization": "Bearer " + env.DISPATCH_PAT, "User-Agent": "TJI-Worker",
                  "Content-Type": "application/json", "Accept": "application/vnd.github+json"},
        body: JSON.stringify({ref: "main", inputs: {envelope}})
      });
      accepted = result.ok;
    } catch { /* Don't expose request details. */ }
    await notify(env, accepted
      ? "✅ Request received. TJI is queued on GitHub. I’ll send the result here."
      : "⚠️ I couldn’t confirm the GitHub run. Please retry later.");
    return new Response("OK");
  }
};
