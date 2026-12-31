import assert from "node:assert/strict";
import { createServer } from "node:http";
import test from "node:test";
import { BrowserSlot, parsePlan, runPlan } from "./browser-plan.mjs";
import { newContext, perform } from "./browser-runtime.mjs";
import { sessions, sessionTool } from "./live.mjs";

const html = `<!doctype html>
  <label for="row">Row</label>
  <select id="row">
    <option value="Foil">Plain</option>
    <optgroup label="Finishes">
      <option value="19" label="Foil">Silver</option>
      <option value="28">Foil</option>
    </optgroup>
  </select>
  <select id="topics" multiple>
    <option value="all" selected>All</option>
    <option value="art">Art</option>
    <optgroup disabled><option value="books">Books</option></optgroup>
  </select>
  <output></output>
  <script>{
    const log = document.querySelector("output");
    for (const select of document.querySelectorAll("select")) {
      select.oninput = () => log.textContent += "input ";
      select.onchange = () => {
        log.textContent += Array.from(select.selectedOptions, option => option.value).join(",") + "/";
      };
    }
    setTimeout(() => {
      document.querySelector("#topics optgroup").disabled = false;
      document.querySelector("#topics").add(new Option("Music", "music"));
    }, 120);
  }</script>`;

const plan = (url, actions) => parsePlan(Buffer.from(JSON.stringify({
  pages: [{ url, actions, includeHtml: false }],
})));

test("select accepts exactly one bounded choice or list of distinct choices", () => {
  const parse = fields => plan("http://127.0.0.1/", [{ select: "#row", ...fields }]);
  for (const valid of [{ index: 0 }, { label: "a".repeat(1024) }, { indices: [] }, { labels: [""] }]) parse(valid);
  for (const invalid of [
    {}, { label: null }, { label: 0 }, { label: "a".repeat(1025) }, { label: ["a"] },
    { index: "1" }, { index: -1 }, { index: 1.5 }, { index: Number.MAX_SAFE_INTEGER + 1 },
    { indices: 1 }, { indices: [0, 0] }, { indices: [-1] }, { indices: [null] },
    { labels: "a" }, { labels: ["a", "a"] }, { labels: [0] }, { labels: ["a".repeat(1025)] },
    { indices: Array.from({ length: 17 }, (_, i) => i) },
    { label: "", index: 0 }, { value: "", label: "" }, { indices: [], labels: [] }, { index: 0, values: [] },
  ]) assert.throws(() => parse(invalid));
});

test("select by label and position matches a Playwright walk through the same options", async () => {
  const server = createServer((req, res) => {
    if (req.url !== "/") return res.writeHead(404).end();
    res.writeHead(200, { "Content-Type": "text/html" }).end(html);
  });
  await new Promise(resolve => server.listen(0, "127.0.0.1", resolve));
  const origin = "http://127.0.0.1:" + server.address().port;
  const slot = new BrowserSlot();
  const live = sessions({ "browser-origin": origin });
  try {
    const context = await newContext(await slot.acquire(10000));
    const page = await context.newPage();
    page.setDefaultTimeout(3000);
    await page.setContent(html);
    const reference = [];
    const actions = [];
    for (const [select, choice, options] of [
      ["#topics", { labels: ["Music", "Books"] }, [{ label: "Music" }, { label: "Books" }]],
      ["#topics", { indices: [3, 1] }, [{ index: 3 }, { index: 1 }]],
      ["#topics", { labels: [] }, []],
      ["#row", { index: 1 }], ["#row", { index: 0 }], ["#row", { index: 2 }],
      ["#row", { label: "Foil" }], ["#row", { value: "Foil" }],
    ]) {
      await page.locator(select).selectOption(options ?? choice);
      const extract = select + " option:checked";
      reference.push(await page.locator(extract).evaluateAll(nodes => nodes.map(node => node.value)));
      actions.push({ select, ...choice }, { extract, attr: "value" });
    }
    reference.push([await page.locator("output").textContent()]);
    assert.deepEqual(reference.slice(0, -1), [
      ["books", "music"], ["art", "music"], [], ["19"], ["Foil"], ["28"], ["19"], ["Foil"],
    ]);
    actions.push({ extract: "output" });
    const { pages } = JSON.parse(await runPlan(plan(origin, actions), slot));
    assert.deepEqual(pages[0].extractions.map(item => item.values), reference);

    const run = (fields, timeout = 3000) => perform(page, { select: "#topics", ...fields }, origin, timeout);
    await page.setContent(html.replace('value="all"', 'value="undefined"'));
    await assert.rejects(run({ labels: ["Art", "Missing"] }, 250));
    await assert.rejects(run({ label: "art" }, 100));
    await assert.rejects(run({ select: "#row", indices: [1] }));
    assert.equal(await page.locator("output").textContent(), "");
    assert.equal(await page.locator("#topics").inputValue(), "undefined");
    await run({ label: "Art" });
    await run({ index: 2 });
    await run({ value: "music" });
    assert.equal(await page.locator("output").textContent(), "input art/input books/input music/");
    await run({ select: "label", value: "28" });
    assert.equal(await page.locator("#row").inputValue(), "28");
    await context.close();
    await slot.close();

    const schema = sessionTool.inputSchema.properties;
    assert.equal(schema.index.minimum, 0);
    assert.equal(schema.labels.maxItems, 16);
    const { session } = await live.call({ op: "open", url: origin });
    const call = (op, selector, fields) => live.call({ op, session, selector, ...fields });
    await assert.rejects(call("select", "#row", { label: "Foil", index: 0 }));
    await call("select", "#row", { index: 1 });
    await call("select", "#topics", { labels: ["Music", "Art"] });
    const result = await call("extract", "option:checked", { attr: "value" });
    assert.deepEqual(result.values, ["19", "art", "music"]);
    await live.call({ op: "close", session });
  } finally {
    await live.shutdown();
    await slot.close();
    server.close();
    server.closeAllConnections();
  }
});
