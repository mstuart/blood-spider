import assert from "node:assert/strict";
import { createServer } from "node:http";
import test from "node:test";
import { waitApi } from "./browser-api.mjs";
import { BrowserSlot, parsePlan, runPlan } from "./browser-plan.mjs";
import { newContext } from "./browser-runtime.mjs";

const origin = "http://127.0.0.1";
const action = { waitApi: "/stock", field: "ready", equals: true };
const plan = (url, minResponses, timeoutMs = 5000) => parsePlan(Buffer.from(JSON.stringify({
  capture: "api",
  api: [{ path: "/stock", query: { batch: "new" }, itemsPath: ["items"], fields: ["id", "ready"] }],
  pages: [{ url, includeHtml: false, actions: [
    { click: "button" }, { ...action, minResponses, timeoutMs },
  ] }],
})));

test("minResponses must fit the request budget after navigation", () => {
  for (const count of [undefined, 1, 255]) plan(origin, count);
  for (const count of [null, 0, -1, 1.5, "2", true, [], 256]) assert.throws(() => plan(origin, count));
});

test("one deadline covers all responses, and each path resumes after its last match", async t => {
  let now = 0;
  t.mock.method(performance, "now", () => now);
  const cursors = new Map();
  const match = { url: origin + "/stock", json: [{ ready: true }, { ready: true }] };
  const records = [match, { url: origin + "/other", json: [] }, { ...match, json: [] }];
  const page = { waitForTimeout(ms) { now += ms; records.push({ ...match, completed: now }); } };
  const wait = opts => waitApi(page, opts, origin, records, (item, deadline) =>
    (item.completed ?? 0) <= deadline, cursors);
  await wait({ ...action, minResponses: 2 });
  assert.equal(now, 50);
  assert.equal(cursors.get("/stock"), 4);
  await wait({ waitApi: "/other" });
  assert.equal(cursors.get("/other"), 2);
  records.push(match, match);
  await wait(action);
  assert.equal(cursors.get("/stock"), 5);
  await wait(action);
  assert.equal(cursors.get("/stock"), 6);
  await assert.rejects(wait({ ...action, minResponses: 3, timeoutMs: 75 }), { name: "TimeoutError" });
  assert.equal(now, 125);
});

test("one click and one wait capture 33 matching replies like Playwright", async () => {
  // More responses than a page has action slots. Include a stale match, a
  // different query, an omitted response and a response with no matching row.
  const path = id => "/stock?batch=new&id=" + id;
  const ids = Array.from({ length: 33 }, (_, i) => i + 1);
  const requests = ["/stock?batch=other&id=100", path(-1), path(0), ...ids.map(path)];
  const html = `<button disabled>Refresh</button><script>
    const button = document.querySelector("button");
    button.onclick = async () => {
      for (const path of ${JSON.stringify(requests)}) await (await fetch(path)).json();
    };
    fetch("${path(99)}").then(() => button.disabled = false);
  </script>`;
  const server = createServer((req, res) => {
    if (req.url === "/") return res.writeHead(200, { "Content-Type": "text/html" }).end(html);
    if (!req.url.startsWith("/stock?")) return res.writeHead(404).end();
    const id = Number(new URL(req.url, origin).searchParams.get("id"));
    res.writeHead(id === -1 ? 503 : 200, { "Content-Type": "application/json" })
      .end(JSON.stringify({ items: [{ id, ready: id > 0, note: "private" }, { id, ready: id > 0 }] }));
  });
  await new Promise(resolve => server.listen(0, "127.0.0.1", resolve));
  const base = origin + ":" + server.address().port;
  const slot = new BrowserSlot();
  try {
    const context = await newContext(await slot.acquire(10000));
    const page = await context.newPage();
    await page.route(base + "/**", async route => {
      await route.fulfill({ response: await route.fetch({ maxRedirects: 0 }) });
    });
    await page.goto(base);
    await page.locator("button:enabled").waitFor();
    const replies = [];
    page.on("response", res => {
      const url = new URL(res.url());
      if (url.pathname === "/stock" && url.searchParams.get("batch") === "new" && res.ok()) {
        replies.push(res.json());
      }
    });
    const last = page.waitForResponse(base + path(33), { timeout: 5000 });
    await page.locator("button").click();
    await last;
    const expected = (await Promise.all(replies)).filter(data => data.items.some(row => row.ready))
      .map(data => data.items.map(({ id, ready }) => ({ id, ready })));
    assert.deepEqual(expected.map(rows => rows[0].id), ids);
    await context.close();

    const output = await runPlan(plan(base, ids.length), slot);
    const [stale, failed, empty, ...matches] = JSON.parse(output).pages[0].network;
    assert.equal(stale.json[0].id, 99);
    assert.equal(failed.omitted, "status");
    assert.equal(empty.json[0].ready, false);
    assert.deepEqual(matches.map(record => record.json), expected);
    assert.doesNotMatch(output, /private|batch=/);
    await assert.rejects(runPlan(plan(base, ids.length + 1, 1000), slot), /action 2 failed \(waitApi timeout\)/);
  } finally {
    await slot.close();
    server.close();
    server.closeAllConnections();
  }
});
