// A pager paints the right page ID on the first row, then appends another
// row after the stability window. Page IDs alone cannot detect this gap.
import assert from "node:assert/strict";
import { EventEmitter } from "node:events";
import test from "node:test";
import { BrowserSlot } from "./browser-plan.mjs";
import { newContext, perform, validate } from "./browser-runtime.mjs";
import { sessionTool } from "./live.mjs";

const origin = "http://127.0.0.1";
const action = {
  collect: "p", loadMore: "button", pageMarker: "b", rowPageAttr: "data-from",
  stableMs: 50, timeoutMs: 500, maxRounds: 2,
};

const guarded = { ...action, rowCountAttr: "data-count" };

// Run the production DOM sampling callback and polling loop on a virtual
// clock. Samples and clicks are deterministic even on a busy test host.
function simulatedPager(t, sample) {
  let now = 0;
  t.mock.method(performance, "now", () => now);
  const clicks = [];
  const page = new EventEmitter();
  const button = {
    count: () => 1, isVisible: () => true, isEnabled: () => true,
    elementHandle: () => ({
      evaluate: fn => fn({ ownerDocument: document }, document),
      click: () => clicks.push(now), dispose() {},
    }),
  };
  const rows = {
    evaluateAll(fn, options) {
      const id = String(clicks.length + 1);
      const [count, names] = sample(id, now - (clicks.at(-1) ?? 0));
      const marker = { textContent: id, getAttribute: name => name === "data-count" ? count : null };
      document.querySelectorAll = () => [marker];
      return fn(names.map(textContent => ({
        textContent, getAttribute: name => name === "data-from" ? id : textContent[0],
      })), options);
    },
  };
  assert.equal(globalThis.document, undefined);
  globalThis.document = { evaluate: fn => fn(document), dispose() {} };
  t.after(() => { delete globalThis.document; });
  Object.assign(page, {
    url: () => origin + "/", mainFrame: () => page, evaluateHandle: fn => fn(),
    locator: css => css === "css=button" ? button : rows,
    waitForTimeout(ms) { now += ms; },
  });
  return { clicks, run: options => perform(page, options, origin, 3000) };
}

test("a count on the marker holds the next click until all rows arrive", async t => {
  const { clicks, run } = simulatedPager(t, (id, elapsed) => {
    if (id === "2") return ["2", elapsed < 200 ? ["B"] : ["B", "C"]];
    return ["1", [id === "1" ? "A" : "D"]];
  });
  const result = await run(guarded);
  assert.deepEqual(result.values, ["A", "B", "C", "D"]);
  assert.equal(result.stopReason, "max-rounds");
  assert.deepEqual(clicks, [50, 300]);
});

test("the expected count must come from a page marker", () => {
  validate(guarded, origin);
  const schema = sessionTool.inputSchema.properties;
  assert.equal(schema.rowCountAttr.pattern, schema.attr.pattern);
  for (const invalid of [
    { collect: "p", loadMore: "button", rowCountAttr: "data-count" },
    { collect: "p", scroll: true, rowCountAttr: "data-count" },
    { wait: "p", rowCountAttr: "data-count" },
    ...[null, true, "", "bad name", "x".repeat(129)].map(rowCountAttr => ({ ...action, rowCountAttr })),
  ]) assert.throws(() => validate(invalid, origin));
});

test("a malformed or mismatched count never authorizes a partial sample", async t => {
  let count;
  const { clicks, run } = simulatedPager(t, () => [count, ["A", "B"]]);
  for (count of [null, "", "2 ", "02", "+2", "2.0", "-2", "2e0", "1001", "0", "1", "3"]) {
    await assert.rejects(run({ ...guarded, limit: 1 }), { name: "TimeoutError" });
  }
  assert.deepEqual(clicks, []);
});

test("count all rows before deduplication and discard incomplete keyed observations", async t => {
  const { run } = simulatedPager(t, (_, elapsed) =>
    ["3", elapsed < 200 ? ["A pending"] : ["A", "A", "B"]]);
  const { rowPageAttr, ...options } = guarded;
  const result = await run({ ...options, keyAttr: "data-id", fields: { name: {} }, limit: 2 });
  assert.deepEqual(result.rows, ["A", "B"].map(key => ({ key, fields: { name: key }, conflicted: false })));
  assert.deepEqual(result.conflicts, []);
});

test("an explicit zero permits a genuinely empty last page without another click", async t => {
  const { clicks, run } = simulatedPager(t, id => id === "1" ? ["1", ["A"]] : ["0", []]);
  const result = await run(guarded);
  assert.deepEqual(result.values, ["A"]);
  assert.equal(result.stopReason, "no-new-values");
  assert.equal(clicks.length, 1);
});

test("Playwright and collect see the same late rows on a paged list", async () => {
  const body = `<!doctype html>
    <b data-count="1">1</b><main><p data-from="1">A</p></main><button>Next</button>
    <script>
      const page = document.querySelector("b");
      const list = document.querySelector("main");
      document.querySelector("button").onclick = function () {
        if (page.textContent === "1") {
          page.textContent = "2";
          page.dataset.count = "2";
          list.innerHTML = '<p data-from="2">B</p>';
          setTimeout(() => {
            if (page.textContent === "2") list.insertAdjacentHTML("beforeend", '<p data-from="2">C</p>');
          }, 300);
        } else {
          page.textContent = "3";
          page.dataset.count = "1";
          list.innerHTML = '<p data-from="3">D</p>';
          this.disabled = true;
        }
      };
    </script>`;
  const slot = new BrowserSlot();
  try {
    const context = await newContext(await slot.acquire(15000));
    const page = await context.newPage();
    const url = origin + "/list";
    await page.route(url, route => route.fulfill({ contentType: "text/html", body }));
    await page.goto(url);
    const rows = page.locator("p");
    const button = page.locator("button");
    const expected = await rows.allTextContents();
    await button.click();
    await rows.nth(1).waitFor({ timeout: 3000 });
    expected.push(...await rows.allTextContents());
    await button.click();
    expected.push(...await rows.allTextContents());
    assert.deepEqual(expected, ["A", "B", "C", "D"]);
    await page.goto(url);
    const collection = await perform(page, { ...guarded, timeoutMs: 3000 }, origin, 3000);
    assert.deepEqual(collection, { url, values: expected, rounds: 2, stopReason: "max-rounds" });
    await context.close();
  } finally {
    await slot.close();
  }
});
