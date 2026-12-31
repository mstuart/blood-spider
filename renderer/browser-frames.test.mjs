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
