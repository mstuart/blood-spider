// Compare a browser plan with an explicit Playwright walk over the same
// recycled rows. The fixture has four windows but only two DOM nodes.
import assert from "node:assert/strict";
import { createServer } from "node:http";
import test from "node:test";
import { BrowserSlot, parsePlan, runPlan } from "./browser-plan.mjs";
import { newContext, perform, validate } from "./browser-runtime.mjs";
import { sessionTool } from "./live.mjs";

function feed(pane, staged = false) {
  return `<!doctype html>
    <style>
      body { margin:0 }
      #pane { ${pane ? "height:180px;overflow:auto" : ""} }
      main { height:calc(${pane ? "180px" : "100vh"} + 600px) }
      section { position:sticky;top:0 }
    </style>
    <div id="pane"><main><section><p></p><p></p></section></main></div>
    <script>
      const source = ${pane ? "document.querySelector('#pane')" : "window"};
      function paint(index) {
        document.querySelectorAll("p").forEach((row, i) => {
          const id = index * 2 + i;
          row.dataset.id = String(id);
          row.textContent = "Item " + id;
        });
        document.body.dataset.index = String(index);
        document.getElementById("pane").setAttribute("aria-busy", "false");
      }
      paint(0);
      source.onscroll = () => {
        const top = source === window ? scrollY : source.scrollTop;
        const index = Math.floor(top / 200);
        // Simulate a framework rebinding keys before fetched labels arrive.
        document.getElementById("pane").setAttribute("aria-busy", "true");
        document.querySelectorAll("p").forEach((row, i) => row.dataset.id = String(index * 2 + i));
        setTimeout(() => paint(index), ${staged ? 240 : 45});
      };
    </script>`;
}

const action = {
  collect: "p", keyAttr: "data-id", fields: { name: {} }, scroll: true,
  stableMs: 80, timeoutMs: 600, maxRounds: 8,
};

test("step size and scroll container are only accepted for scroll collection", () => {
  const { scroll, ...base } = action;
  const origin = "http://127.0.0.1";
  for (const scrollBy of [1, 4096]) validate({ ...action, scrollBy, scrollContainer: "#pane" }, origin);
  for (const scrollBy of [0, -1, 0.25, 4097, "50", true, null]) {
    assert.throws(() => validate({ ...action, scrollBy }, origin));
  }
  for (const scrollContainer of ["", "a >> b", "x".repeat(2049), null, false]) {
    assert.throws(() => validate({ ...action, scrollContainer }, origin));
  }
  for (const extra of [{ scrollBy: 100 }, { scrollContainer: "#pane" }]) {
    assert.throws(() => validate({ ...base, loadMore: "button", ...extra }, origin));
  }
  assert.equal(sessionTool.inputSchema.properties.scrollBy.maximum, 4096);
});

test("step through delayed virtual rows in a document, a pane and a same-origin frame", async () => {
  const server = createServer((req, res) => {
    if (req.url === "/robots.txt") return res.writeHead(404).end();
    res.writeHead(200, { "Content-Type": "text/html" });
    res.end(req.url === "/frame" ? '<iframe src="/pane"></iframe>' : feed(req.url !== "/", req.url === "/staged"));
  });
  await new Promise(resolve => server.listen(0, "127.0.0.1", resolve));
  const origin = "http://127.0.0.1:" + server.address().port;
  const slot = new BrowserSlot();
  try {
    const browser = await slot.acquire(15000);
    const context = await newContext(browser);
    const page = await context.newPage();
    await page.setContent(feed(true));
    const expected = [];
    for (let i = 0; i < 4; i++) {
      await page.locator("#pane").evaluate((el, top) => el.scrollTop = top, 200 * i);
      await page.locator(`body[data-index="${i}"]`).waitFor({ timeout: 3000 });
      expected.push(...await page.locator("p").evaluateAll(nodes => nodes.map(el => ({
        key: el.dataset.id, fields: { name: el.textContent }, conflicted: false,
      }))));
    }
    assert.equal(expected.length, 8);
    // A container selector must identify exactly one measurable element.
    await page.route(origin + "/pane", route => route.fulfill({ contentType: "text/html", body: feed(true) }));
    await page.goto(origin + "/pane");
    for (const scrollContainer of ["p", "#missing"]) {
      await assert.rejects(perform(page, { ...action, scrollContainer }, origin, 3000));
    }
    await context.close();

    const spec = (path, options) => ({
      url: origin + path, includeHtml: false, actions: [{ ...action, ...options }],
    });
    const pane = { scrollBy: 200, scrollContainer: "#pane" };
    const plan = parsePlan(Buffer.from(JSON.stringify({
      frames: true, timeoutMs: 30000,
      pages: [
        spec("/", {}), spec("/pane", {}), spec("/", { scrollBy: 200 }),
        spec("/pane", { ...pane, scrollBy: 100 }), spec("/frame", { ...pane, frame: "iframe" }),
        spec("/pane", { ...pane, scrollBy: 100, maxRounds: 1 }),
        spec("/pane", { ...pane, limit: 5 }),
        spec("/staged", { ...pane, collect: '#pane[aria-busy="false"] p', timeoutMs: 1200 }),
      ],
    })));
    const result = JSON.parse(await runPlan(plan, slot));
    const [jump, outside, stepped, nested, frame, capped, limited, staged] = result.pages.map(p => p.collections[0]);
    assert.deepEqual(jump.rows, [...expected.slice(0, 2), ...expected.slice(-2)]);
    assert.deepEqual(outside.rows, expected.slice(0, 2));
    for (const collection of [stepped, nested, frame, staged]) {
      assert.deepEqual(collection.rows, expected);
      assert.deepEqual(collection.conflicts, []);
      assert.equal(collection.stopReason, "no-new-keys");
    }
    assert.equal(frame.url, origin + "/pane");
    assert.equal(nested.rounds, 7);
    assert.equal(capped.stopReason, "max-rounds");
    assert.equal(capped.rounds, 1);
    assert.deepEqual(limited.rows, expected.slice(0, 5));
    assert.equal(limited.stopReason, "limit");
  } finally {
    await slot.close();
    server.close();
  }
});
