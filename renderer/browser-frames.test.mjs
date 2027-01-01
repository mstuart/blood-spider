// Compare an embedded panel refreshed by replacing its iframe with
// Playwright's live frame locator. Only a read-only wait can be repeated.
import assert from "node:assert/strict";
import { createServer } from "node:http";
import test from "node:test";
import { BrowserSlot, parsePlan, runPlan } from "./browser-plan.mjs";
import { newContext, perform } from "./browser-runtime.mjs";

const fixtures = {
  "/": `<!doctype html>
    <iframe id="card" src="/loading"></iframe>
    <button id="update">Refresh</button>
    <script>
      document.querySelector("button").onclick = () => setTimeout(() => {
        const next = document.createElement("iframe");
        next.id = "card";
        next.src = "/ready";
        document.querySelector("iframe").replaceWith(next);
      }, 120);
    </script>`,
  "/loading": '<p>Loading</p><button disabled>Apply</button>',
  "/ready": '<p data-state="ready">Ready</p><p>More</p><button onclick="this.textContent=1">Apply</button>',
};

test("a panel replacement rebinds waits, preserves origin checks and never replays clicks", async () => {
  const server = createServer((req, res) => {
    const body = fixtures[req.url];
    res.writeHead(body ? 200 : 404, { "Content-Type": "text/html" }).end(body);
  });
  await new Promise(resolve => server.listen(0, "127.0.0.1", resolve));
  const origin = "http://127.0.0.1:" + server.address().port;
  const slot = new BrowserSlot();
  const frame = "iframe#card";
  const plan = actions => parsePlan(Buffer.from(JSON.stringify({
    frames: true, pages: [{ url: origin + "/", actions, includeHtml: false }],
  })));
  try {
    const context = await newContext(await slot.acquire(15000));
    const page = await context.newPage();
    page.setDefaultTimeout(4000);
    await page.route("**/*", route => {
      const url = new URL(route.request().url());
      const body = url.origin === origin && fixtures[url.pathname];
      return body ? route.fulfill({ contentType: "text/html", body }) : route.abort();
    });
    const run = action => perform(page, { frame, ...action }, origin, 4000);
    const reference = page.frameLocator(frame);
    const ready = '[data-state="ready"]';
    for (const wait of [
      { wait: ready }, { wait: "p", text: "Ready" },
      { wait: "p", attr: "data-state", value: "ready" },
      { wait: "p", minCount: 2, stableMs: 80 },
    ]) {
      await page.goto(origin);
      const both = Promise.allSettled([run(wait), reference.locator(ready).waitFor()]);
      await page.locator("#update").click();
      for (const result of await both) assert.equal(result.status, "fulfilled", result.reason?.message);
      const values = await reference.locator("p").allTextContents();
      assert.deepEqual(values, ["Ready", "More"]);
      assert.deepEqual(await run({ extract: "p" }), { url: origin + "/ready", values, truncated: false });
    }

    await page.goto(origin);
    const once = assert.rejects(run({ click: "button" }));
    await page.locator("#update").click();
    await once;
    await reference.locator(ready).waitFor();
    assert.equal(await reference.locator("button").textContent(), "Apply");

    // Frame lookup belongs to the same wait deadline. A valid replacement
    // appearing after the deadline must not turn a timeout into success.
    await page.evaluate(() => setTimeout(() => document.querySelector("iframe").id = "late", 450));
    await assert.rejects(run({ frame: "#late", wait: "p", timeoutMs: 75 }));
    await assert.rejects(run({ frame: "#update", wait: "p", timeoutMs: 100 }));
    await page.setContent('<iframe id="card" srcdoc="<p>Private</p>"></iframe>');
    await assert.rejects(run({ wait: "p", timeoutMs: 150 }));
    await context.close();

    const actions = [{ click: "#update" }, { frame, wait: "p", text: "Ready" }, { frame, extract: "p" }];
    const { pages } = JSON.parse(await runPlan(plan(actions), slot));
    assert.deepEqual(pages[0].extractions, [
      { url: origin + "/ready", values: ["Ready", "More"], truncated: false },
    ]);
  } finally {
    await slot.close();
    server.close();
  }
});

test("a wait follows the active frame while a cached tab stays attached", async t => {
  const origin = "http://127.0.0.1:8765";
  const frame = "iframe.active";
  const tabs = {
    "/": '<iframe class="active" src="/cached"></iframe><iframe hidden src="/chosen"></iframe>',
    "/cached": "<p>Loading old items</p>",
    "/chosen": "<p>Loading new items</p>",
  };
  const slot = new BrowserSlot();
  try {
    const context = await newContext(await slot.acquire(15000));
    const page = await context.newPage();
    page.setDefaultTimeout(4000);
    await page.route("**/*", route => {
      const url = new URL(route.request().url());
      const body = url.origin === origin && tabs[url.pathname];
      return body ? route.fulfill({ contentType: "text/html", body }) : route.abort();
    });
    const run = action => perform(page, { frame, ...action }, origin, 4000);
    for (const wait of [
      { wait: "p", attr: "data-state", value: "ready" },
      { wait: "p", minCount: 2, stableMs: 150 },
    ]) {
      for (const ready of [false, true]) {
        await page.goto(origin);
        const cached = page.frame({ url: origin + "/cached" });
        // Switch tabs only after Spider starts reading the old frame.
        // Keep all selector resolution and DOM reads in Playwright.
        const started = Promise.withResolvers();
        const locate = cached.locator.bind(cached);
        t.mock.method(cached, "locator", (...args) => {
          started.resolve(true);
          return locate(...args);
        });
        const pending = run({ ...wait, timeoutMs: ready ? 4000 : 1200 });
        const outcome = ready ? pending : assert.rejects(pending, { name: "TimeoutError" });
        assert.equal(await Promise.race([started.promise, outcome]), true, "expected a read on the cached tab");

        await page.evaluate(ready => {
          const [old, current] = document.querySelectorAll("iframe");
          old.className = "";
          old.hidden = true;
          current.className = "active";
          current.hidden = false;
          const finished = ready ? current : old;
          finished.contentDocument.body.innerHTML = '<p data-state="ready">First</p><p>Second</p>';
        }, ready);
        // An in-flight Playwright wait can itself have resolved the old tab.
        // Read the selected frame afresh after the switch.
        const reference = page.frameLocator(frame).locator("p");
        const values = await reference.allTextContents();
        assert.deepEqual(values, ready ? ["First", "Second"] : ["Loading new items"]);
        await outcome;
        assert.equal(cached.isDetached(), false);
        assert.deepEqual(await run({ extract: "p" }), { url: origin + "/chosen", values, truncated: false });
      }
    }
    await context.close();
  } finally {
    await slot.close();
  }
});

test("a child reload restarts list stability even at the same URL", t => checkListReload(t, "iframe#card"));
test("a page reload restarts list stability even at the same URL", t => checkListReload(t));

async function checkListReload(t, frame) {
  const origin = "http://127.0.0.1:8765";
  const slot = new BrowserSlot();
  try {
    const context = await newContext(await slot.acquire(15000));
    const page = await context.newPage();
    await page.route(origin + "/", route => route.fulfill({
      contentType: "text/html", body: '<iframe id="card" src="/items"></iframe>',
    }));
    await page.route(origin + "/items", route => route.fulfill({
      contentType: "text/html", body: "<p>Loading</p>",
    }));
    await page.goto(frame ? origin : origin + "/items");
    const target = frame ? page.frame({ url: origin + "/items" }) : page;
    const rows = (frame ? page.frameLocator(frame) : page).locator("p");
    // Schedule the reload and the delayed update between real DOM samples.
    // Advance only the polling clock to avoid racing Chromium on busy hosts.
    let now = 0;
    t.mock.method(performance, "now", () => now);
    t.mock.method(target, "waitForTimeout", async ms => {
      now += ms;
      if (now === 100) {
        if (frame) await target.goto(target.url());
        else await page.reload();
        assert.equal(await rows.textContent(), "Loading");
      }
      if (now === 150) await target.evaluate(() => document.querySelector("p").textContent = "Ready");
      // A history update leaves the document in place.
      if (now === 200) await target.evaluate(() => history.replaceState({}, "", "#ready"));
    });
    const wait = timeoutMs => perform(page, { frame, wait: "p", stableMs: 100, timeoutMs }, origin, 4000);
    await wait(500);
    assert.equal(now, 250);
    const result = await perform(page, { frame, extract: "p" }, origin, 4000);
    assert.deepEqual(result.values, ["Ready"]);
    assert.deepEqual(result.values, await rows.allTextContents());

    // Reset stability on reload, but preserve the original deadline.
    await target.goto(origin + "/items");
    now = 0;
    await assert.rejects(wait(175), { name: "TimeoutError" });
    assert.equal(now, 175);
    await context.close();
  } finally {
    await slot.close();
  }
}
