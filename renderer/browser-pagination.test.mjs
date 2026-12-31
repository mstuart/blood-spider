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

// The pager and first row change immediately. Clicking before the second
// row catches up skips the middle item and can record a spurious conflict.
const earlyPager = `<!doctype html>
  <p data-id="A" data-from="1">First</p><p data-id="B" data-from="1">Second</p>
  <b data-page="1">1</b><button>Next</button>
  <script>
    const marker = document.querySelector("b");
    const [first, last] = document.querySelectorAll("p");
    document.querySelector("button").onclick = function() {
      const next = Number(marker.dataset.page) + 1;
      marker.dataset.page = marker.textContent = first.dataset.from = next;
      last.textContent = "Loading";
      if (next === 3) delete last.dataset.from;
      setTimeout(() => {
        if (Number(marker.dataset.page) !== next) return;
        last.dataset.id = next === 2 ? "C" : "D";
        last.textContent = next === 2 ? "Middle" : "Last";
        last.dataset.from = next;
      }, 300);
    };
  </script>`;

const action = {
  collect: "p", loadMore: "button", pageMarker: "b", stableMs: 60, timeoutMs: 2500, maxRounds: 2,
};

test("page markers belong to a loadMore control and support literal attributes", () => {
  const origin = "http://127.0.0.1";
  const { pageMarker, ...base } = action;
  validate(action, origin);
  validate({ ...action, pageAttr: "data-page", rowPageAttr: "data-from" }, origin);
  validate({ ...action, rowPageAttr: "data-from" }, origin);
  for (const invalid of [
    { ...base, pageAttr: "data-page" }, { wait: "p", pageMarker }, { collect: "p", scroll: true, pageMarker },
    { collect: "p", scroll: true, pageAttr: "data-page" },
    { ...base, rowPageAttr: "data-from" }, { collect: "p", scroll: true, rowPageAttr: "data-from" },
    { extract: "p", rowPageAttr: "data-from" },
    ...[false, null, 42, "", "bad name", "x".repeat(129)].map(rowPageAttr => ({ ...action, rowPageAttr })),
    ...[false, null, 42, "", " ", "a >> b", "x".repeat(2049)].map(pageMarker => ({ ...base, pageMarker })),
    ...[false, null, "", "bad name"].map(pageAttr => ({ ...action, pageAttr })),
  ]) assert.throws(() => validate(invalid, origin));
  const schema = sessionTool.inputSchema.properties;
  assert.equal(schema.pageAttr.pattern, schema.attr.pattern);
  assert.equal(schema.rowPageAttr.pattern, schema.attr.pattern);
  assert.equal(schema.pageMarker.maxLength, schema.selector.maxLength);
});

test("page markers cross a duplicate window and exclude stale rows in plans, frames and live sessions", async () => {
  const server = createServer((req, res) => {
    if (req.url === "/robots.txt") return res.writeHead(404).end();
    res.writeHead(200, { "Content-Type": "text/html" });
    if (req.url === "/early") return res.end(earlyPager);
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
      { url: origin + "/early", actions: [{ ...keyed, limit: 4, rowPageAttr: "data-from" }] },
    ] })));
    const { pages } = JSON.parse(await runPlan(plan, slot));
    assert.deepEqual(pages[0].collections, [{ url, values: [...expected], rounds: 2, stopReason: "max-rounds" }]);
    assert.deepEqual(pages[1].collections, [{
      url, rows: [...expected].map((name, i) => ({ key: "AB"[i], fields: { name }, conflicted: false })),
      conflicts: [], rounds: 2, stopReason: "limit",
    }]);
    const names = ["First", "Second", "Middle", "Last"];
    assert.deepEqual(pages[2].collections, [{
      url: origin + "/early",
      rows: names.map((name, i) => ({ key: "ABCD"[i], fields: { name }, conflicted: false })),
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
    await live.call({ op: "navigate", session, url: origin + "/early" });
    await assert.rejects(live.call({ op: "collect", session, selector, ...args, rowPageAttr: "bad name" }));
    const early = await live.call({ op: "collect", session, selector, ...args, rowPageAttr: "data-from" });
    assert.deepEqual(early.values, names);
    assert.equal(early.rounds, 2);
    assert.equal(early.stopReason, "max-rounds");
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
    const guarded = { rowPageAttr: "data-from" };
    await assert.rejects(run(guarded));
    await assert.rejects(run({ ...guarded, collect: "aside" }));
    await page.locator("p").evaluate(row => {
      row.dataset.from = "1";
      row.insertAdjacentHTML("afterend", '<p data-from="1 ">Stale</p>');
    });
    await assert.rejects(run({ ...guarded, limit: 1 }));
    assert.equal(await page.locator("button").getAttribute("data-clicks"), null);
    await page.locator("p").last().evaluate(row => row.remove());
    await assert.rejects(run({ ...guarded, timeoutMs: 1500 }));
    assert.equal(await page.locator("button").getAttribute("data-clicks"), "1");

    await page.goto(origin + "/plain");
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
