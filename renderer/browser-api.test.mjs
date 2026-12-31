import assert from "node:assert/strict";
import { createServer } from "node:http";
import test from "node:test";
import { apiRecord } from "./browser-api.mjs";
import { BrowserSlot, parsePlan, runPlan } from "./browser-plan.mjs";
import { newContext } from "./browser-runtime.mjs";

const query = { sku: "blue pen", region: "EU" };
const background = "/stock?sku=preview&region=EU";
const selected = "/stock?private=secret&region=EU&sku=blue+pen";
const paths = [background, "/stock?sku=blue%20pen", selected + "&sku=preview", selected];
const html = (requests) => `<button>Stock</button><script>
  document.querySelector("button").onclick = async function () {
    for (const path of ${JSON.stringify(requests)}) await fetch(path);
    this.textContent = "Done";
  };
</script>`;
const json = (path) => ({ ready: true, price: path === selected ? 25 : 9 });
const plan = (url, filter, timeoutMs = 3000) => parsePlan(Buffer.from(JSON.stringify({
  capture: "api", api: [{ path: "/stock", fields: ["ready", "price"], query: filter }],
  pages: [{ url, includeHtml: false, actions: [
    { click: "button" }, { wait: "button", text: "Done" },
    { waitApi: "/stock", field: "ready", equals: true, timeoutMs },
  ] }],
})));

test("reject malformed or oversized query filters before launching Chromium", () => {
  for (const filter of [null, [], {}, true, "sku", { sku: 1 }, { sku: null }, { sku: ["x"] },
    { "": "x" }, { "bad&key": "x" }, { ["x".repeat(65)]: "x" }, { sku: "x".repeat(1025) },
    Object.fromEntries(Array.from({ length: 17 }, (_, i) => [i, "x"]))]) {
    assert.throws(() => plan("http://127.0.0.1/", filter));
  }
});

test("match decoded query pairs once and leave omission rules intact", () => {
  const url = "http://127.0.0.1/stock";
  const { api } = plan(url, { sku: "A+B", empty: "" });
  const record = (search, status = 200) => apiRecord(new URL(url + search), "xhr",
    { ok: status === 200, status }, "application/json", Buffer.from('{"price":25}'), api, 100);
  for (const search of ["?sku=A+B&empty", "?sku=A%2BB", "?SKU=A%2BB&empty", "?sku=a%2Bb&empty",
    "?sku=A%2BB&%73ku=A%2BB&empty", "?sku=A%2BB&empty=&empty"]) {
    assert.equal(record(search), undefined);
    assert.equal(record(search, 503), undefined);
  }
  assert.deepEqual(record("?empty&%73ku=A%2BB").json, { ready: null, price: 25 });
  assert.equal(record("?empty=&sku=A%2BB", 503).omitted, "status");
});

test("a selected stock response agrees with a Playwright URL predicate", async () => {
  const hits = [];
  const server = createServer((req, res) => {
    if (req.url === "/robots.txt") return res.writeHead(404).end();
    if (paths.includes(req.url)) {
      hits.push(req.url);
      return res.writeHead(200, { "Content-Type": "application/json" }).end(JSON.stringify(json(req.url)));
    }
    res.writeHead(200, { "Content-Type": "text/html" }).end(html(req.url === "/" ? paths : [background]));
  });
  await new Promise(resolve => server.listen(0, "127.0.0.1", resolve));
  const origin = "http://127.0.0.1:" + server.address().port;
  const slot = new BrowserSlot();
  try {
    const context = await newContext(await slot.acquire(10000));
    const page = await context.newPage();
    await page.route("**/*", route => {
      const url = new URL(route.request().url());
      if (url.origin !== origin) return route.abort();
      return url.pathname === "/" ? route.fulfill({ contentType: "text/html", body: html(paths) })
        : route.fulfill({ json: json(url.pathname + url.search) });
    });
    await page.goto(origin);
    const response = page.waitForResponse(res => {
      const url = new URL(res.url());
      return url.pathname === "/stock" && url.searchParams.get("region") === "EU" &&
        url.searchParams.getAll("sku").length === 1 && url.searchParams.get("sku") === "blue pen";
    }, { timeout: 5000 });
    await page.locator("button").click();
    const expected = await (await response).json();
    assert.equal(expected.price, 25);
    await context.close();

    const broad = JSON.parse(await runPlan(plan(origin + "/preview"), slot));
    assert.equal(broad.pages[0].network[0].json.price, 9);
    hits.length = 0;
    const output = await runPlan(plan(origin, query), slot);
    assert.deepEqual(hits, paths);
    assert.deepEqual(JSON.parse(output).pages[0].network, [
      { url: origin + "/stock", method: "GET", type: "fetch", status: 200, json: expected },
    ]);
    assert.doesNotMatch(output, /secret|sku|region|blue pen/);
    await assert.rejects(runPlan(plan(origin + "/preview", query, 100), slot), /page 1 action 3 failed/);
  } finally {
    await slot.close();
    server.close();
    server.closeAllConnections();
  }
});
