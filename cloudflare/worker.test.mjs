import test from "node:test";
import assert from "node:assert/strict";
import worker from "./worker.mjs";

test("only authenticated private requests dispatch and acknowledge", async t => {
  const env = {OWNER_ID:"42", HOOK_SECRET:"test", BOT_TOKEN:"fake", DISPATCH_PAT:"fake"};
  const calls = [];
  t.mock.method(globalThis, "fetch", async (url, options) => {
    calls.push([url, JSON.parse(options.body)]);
    return new Response(null, {status: calls.length === 3 ? 403 : 200});
  });
  function send(id, secret = "test") {
    return worker.fetch(new Request("https://example.com/telegram", {
      method:"POST", headers:{"X-Telegram-Bot-Api-Secret-Token":secret},
      body: JSON.stringify({update_id:10,message:{date:123,from:{id},chat:{id,type:"private"},text:"/tji"}})
    }),env);
  }
  assert.equal((await send(42,"wrong")).status,403);
  await send(99);
  assert.equal(calls.length,0);
  await send(42);
  assert.equal(calls[0][1].ref,"main");
  assert.ok(calls[0][1].inputs.envelope);
  assert.match(calls[1][1].text,/queued/);
  await send(42);
  assert.match(calls[3][1].text,/couldn’t confirm/);
});
