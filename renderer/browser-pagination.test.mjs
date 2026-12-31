// A pager may change history before replacing rows. Page two intentionally
// repeats page one, so distinct keys alone cannot tell us when to click.
import assert from "node:assert/strict";
import { createServer } from "node:http";
import test from "node:test";
import { BrowserSlot, parsePlan, runPlan } from "./browser-plan.mjs";
import { newContext, perform, validate } from "./browser-runtime.mjs";
import { sessions, sessionTool } from "./live.mjs";

const pager = `<!doctype html>
  <p data-id="A">First</p><b data-page="1">1</b><button>Next</button>
  <script>
    const marker = document.querySelector("b");
    const row = document.querySelector("p");
    let index = 1;
    document.querySelector("button").onclick = function() {
      const next = ++index;
      this.dataset.clicks = next - 1;
      if (location.pathname === "/history") history.pushState({}, "", "?page=" + next);
      row.dataset.id = row.textContent = "Loading";
      setTimeout(() => {
        row.dataset.id = next === 2 ? "A" : "B";
        row.textContent = next === 2 ? "First" : "Last";
        marker.dataset.page = marker.textContent = next;
        if (next === 3) this.disabled = true;
      }, 250);
    };
  </script>`;

const action = {
  collect: "p", loadMore: "button", pageMarker: "b", stableMs: 60, timeoutMs: 2500, maxRounds: 2,
};

test("page markers belong to a loadMore control and support literal attributes", () => {
  const origin = "http://127.0.0.1";
  const { pageMarker, ...base } = action;
  validate(action, origin);
  validate({ ...action, pageAttr: "data-page" }, origin);
  for (const invalid of [
    { ...base, pageAttr: "data-page" }, { wait: "p", pageMarker }, { collect: "p", scroll: true, pageMarker },
    { collect: "p", scroll: true, pageAttr: "data-page" },
    ...[false, null, 42, "", " ", "a >> b", "x".repeat(2049)].map(pageMarker => ({ ...base, pageMarker })),
    ...[false, null, "", "bad name"].map(pageAttr => ({ ...action, pageAttr })),
  ]) assert.throws(() => validate(invalid, origin));
  const schema = sessionTool.inputSchema.properties;
  assert.equal(schema.pageAttr.pattern, schema.attr.pattern);
  assert.equal(schema.pageMarker.maxLength, schema.selector.maxLength);
});

test("page markers cross a duplicate window and exclude stale rows in plans, frames and live sessions", async () => {
  const server = createServer((req, res) => {
    if (req.url === "/robots.txt") return res.writeHead(404).end();
    res.writeHead(200, { "Content-Type": "text/html" });
    res.end(req.url === "/frame" ? '<iframe src="/history"></iframe>' : pager);
  });
  await new Promise(resolve => server.listen(0, "127.0.0.1", resolve));
  const origin = "http://127.0.0.1:" + server.address().port;
  const slot = new BrowserSlot();
  const live = sessions({ "browser-origin": origin });
  try {
    const context = await newContext(await slot.acquire(15000));
    const page = await context.newPage();
    await page.route(origin + "/history", route => route.fulfill({ contentType: "text/html", body: pager }));
    await page.goto(origin + "/history");
    const expected = new Set();
    for (let index = 1; index <= 3; index++) {
      if (index > 1) await page.locator("button").click();
      await page.locator(`b[data-page="${index}"]`).waitFor({ timeout: 5000 });
      expected.add(await page.locator("p").textContent());
    }
    const url = page.url();
    assert.equal(url, origin + "/history?page=3");
    assert.deepEqual([...expected], ["First", "Last"]);
    await context.close();

    const keyed = { ...action, keyAttr: "data-id", fields: { name: {} }, pageAttr: "data-page", limit: 2 };
    const plan = parsePlan(Buffer.from(JSON.stringify({ frames: true, pages: [
      { url: origin + "/history", actions: [action] },
      { url: origin + "/frame", actions: [{ ...keyed, frame: "iframe" }] },
    ] })));
    const { pages } = JSON.parse(await runPlan(plan, slot));
    assert.deepEqual(pages[0].collections, [{ url, values: [...expected], rounds: 2, stopReason: "max-rounds" }]);
    assert.deepEqual(pages[1].collections, [{
      url, rows: [...expected].map((name, i) => ({ key: "AB"[i], fields: { name }, conflicted: false })),
      conflicts: [], rounds: 2, stopReason: "limit",
    }]);
    await slot.close();

    const { session } = await live.call({ op: "open", url: origin + "/history" });
    const { collect: selector, ...args } = action;
    const result = await live.call({ op: "collect", session, selector, ...args, pageAttr: "data-page" });
    assert.equal(result.url, url);
    assert.deepEqual(result.values, [...expected]);
    await live.call({ op: "navigate", session, url: origin + "/plain" });
    const plain = await live.call({ op: "collect", session, selector, ...args });
    assert.equal(plain.url, origin + "/plain");
    assert.deepEqual(plain.values, [...expected]);
    await live.call({ op: "close", session });
  } finally {
    await live.shutdown();
    await slot.close();
    server.close();
  }
});

test("a stale, ambiguous or recycled marker cannot trigger another click or authorize a reload", async () => {
  const origin = "http://127.0.0.1";
  const slot = new BrowserSlot();
  try {
    const context = await newContext(await slot.acquire(15000));
    const page = await context.newPage();
    await page.route(origin + "/*", route => route.fulfill({ contentType: "text/html", body: pager }));
    const run = options => perform(page, { ...action, timeoutMs: 500, ...options }, origin, 3000);
    await page.goto(origin + "/plain");
    for (const options of [
      { pageMarker: "aside" }, { pageMarker: "b,p" }, { pageAttr: "missing" },
    ]) await assert.rejects(run(options));
    assert.equal(await page.locator("button").getAttribute("data-clicks"), null);

    await page.locator("button").evaluate(button => {
      button.onclick = () => {
        const n = Number(button.dataset.clicks ?? 0) + 1;
        button.dataset.clicks = n;
        document.querySelector("p").textContent = "Item " + n;
        document.querySelector("b").textContent = n === 1 ? "2" : "1";
      };
    });
    await assert.rejects(run({ maxRounds: 3, timeoutMs: 1500 }));
    assert.equal(await page.locator("button").getAttribute("data-clicks"), "2");

    await page.goto(origin + "/history");
    const { pageMarker, ...legacy } = action;
    await assert.rejects(perform(page, legacy, origin, 3000));
    await page.goto(origin + "/plain");
    await page.locator("button").evaluate(button => {
      document.querySelector("b").textContent = "initial";
      button.onclick = () => location.reload();
    });
    await assert.rejects(run({ maxRounds: 1, timeoutMs: 2000 }));
    assert.equal(await page.locator("b").textContent(), "1");
    assert.equal(await page.locator("button").getAttribute("data-clicks"), null);
    await context.close();
  } finally {
    await slot.close();
  }
});
