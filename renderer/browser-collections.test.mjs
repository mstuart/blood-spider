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
          const label = document.createElement("span");
          label.dataset.item = String(id);
          label.textContent = "Item " + id;
          row.replaceChildren(label);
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

test("a count-only wait rejects a matching sample that finishes after the deadline", async t => {
  let now = 0;
  t.mock.method(performance, "now", () => now);
  function wait(readyAt, delay) {
    const page = {
      waitForTimeout(ms) { now += ms; },
      locator: () => ({
        evaluateAll(fn, options) {
          if (now < readyAt) return fn([], options);
          now += delay;
          return fn([{ textContent: delay ? "late" : "ready" }], options);
        },
      }),
    };
    return perform(page, { wait: "li", minCount: 1, timeoutMs: 100 }, "http://127.0.0.1", 3000);
  }
  await assert.rejects(wait(100, 600), { name: "TimeoutError" });
  assert.equal(now, 700);
  now = 0;
  await wait(50, 0);
  assert.equal(now, 50);
});

test("plan action timeouts report only the indices and a known kind", async ({ mock }) => {
  // Run real polling loops against a stopped list and a virtual clock.
  let now = 0;
  mock.method(performance, "now", () => now);
  mock.method(globalThis, "fetch", async () => new Response(null, { status: 404 }));
  const url = "http://127.0.0.1/secret";
  const devtools = { on() {}, send: async () => ({ frameTree: {} }) };
  const context = { routeWebSocket() {}, newCDPSession: () => devtools, newPage: () => page };
  const slot = { acquire: () => ({ newContext: () => context }), close() {} };
  const page = {
    url: () => url, context: () => context, mainFrame() {}, setDefaultTimeout() {},
    on() {}, off() {}, goto() {}, async close() {}, waitForTimeout(ms) { now += ms; },
    locator: selector => ({
      evaluateAll: () => ({ values: [["secret", null]], truncated: false }),
      first: () => ({
        textContent: () => "",
        waitFor() {
          if (selector === "css=#bad") throw new Error("TimeoutError: secret");
          throw new DOMException("secret", "TimeoutError");
        },
      }),
    }),
  };
  const collect = { ...action, fields: { name: { selector: ".secret", required: true } } };
  for (const [step, expected] of [
    [collect, " (collect timeout)"], [{ wait: "#secret" }, " (wait timeout)"],
    [{ wait: "p", text: "secret", timeoutMs: 100 }, " (wait timeout)"],
    [{ waitApi: "/secret", timeoutMs: 100 }, " (waitApi timeout)"], [{ wait: "#bad" }, ""],
  ]) {
    const plan = parsePlan(Buffer.from(JSON.stringify({
      capture: "api", api: [{ path: "/secret", fields: ["secret"] }],
      pages: [{ url, actions: [{ waitMs: 1 }, step] }],
    })));
    await assert.rejects(runPlan(plan, slot), { message: "page 1 action 2 failed" + expected });
  }
});

test("shadow lookup only applies to a named field with a CSS selector", () => {
  const origin = "http://127.0.0.1";
  const field = { selector: ".price", shadow: true };
  validate({ ...action, fields: { price: field } }, origin);
  assert.throws(() => validate({ ...action, shadow: true }, origin));
  for (const price of [{ shadow: true }, { ...field, shadow: "open" },
    { ...field, selector: "" }, { ...field, selector: "a >> button" }]) {
    assert.throws(() => validate({ ...action, fields: { price } }, origin));
  }
  const schema = sessionTool.inputSchema.properties.fields.additionalProperties;
  assert.equal(schema.properties.shadow.type, "boolean");
});

test("matching a field to its row key requires a strict descendant and an attribute name", () => {
  const origin = "http://127.0.0.1";
  const name = { selector: "span", required: true, matchKeyAttr: "data-item" };
  validate({ ...action, fields: { name } }, origin);
  for (const field of [{ matchKeyAttr: "data-item", required: true },
    { selector: "span", matchKeyAttr: "data-item" }, { ...name, required: false },
    ...[true, null, "", "bad name", "x".repeat(129)].map(matchKeyAttr => ({ ...name, matchKeyAttr }))]) {
    assert.throws(() => validate({ ...action, fields: { name: field } }, origin));
  }
  assert.throws(() => validate({ ...action, matchKeyAttr: "data-item" }, origin));
  const schema = sessionTool.inputSchema.properties.fields.additionalProperties.properties;
  assert.equal(schema.matchKeyAttr.pattern, schema.attr.pattern);
});

const cards = `<!doctype html><x-card data-id="A"><i>Local</i></x-card>
  <x-card data-id="B"></x-card><button>More</button>
  <script>
    const [a, b] = document.querySelectorAll("x-card");
    function paint(card, price) {
      const root = card.shadowRoot ?? card.attachShadow({mode: "open"});
      root.innerHTML = '<i>Remote</i><x-price></x-price><x-extra></x-extra>';
      root.querySelector("x-price").attachShadow({mode: "open"}).innerHTML =
        '<a data-item="' + card.dataset.id + '" href="/item/' + card.dataset.id + '">' + price + '</a>';
      root.querySelector("x-extra").attachShadow({mode: "closed"}).innerHTML = "<b>Private</b>";
    }
    paint(a, "$42");
    paint(b, "$75");
    document.querySelector("button").onclick = () => {
      a.dataset.id = "C";
      setTimeout(() => { paint(a, "$95"); paint(b, "$80"); document.body.id = "ready" }, 350);
    };
  </script>`;

test("keyed rows read nested open components together as hosts are reused", async () => {
  const server = createServer((req, res) => {
    if (req.url === "/robots.txt") return res.writeHead(404).end();
    res.writeHead(200, { "Content-Type": "text/html" });
    res.end(req.url === "/frame" ? '<iframe src="/cards"></iframe>' : cards);
  });
  await new Promise(resolve => server.listen(0, "127.0.0.1", resolve));
  const origin = "http://127.0.0.1:" + server.address().port;
  const slot = new BrowserSlot();
  try {
    const context = await newContext(await slot.acquire(15000));
    const page = await context.newPage();
    await page.route(origin + "/cards", route => route.fulfill({ contentType: "text/html", body: cards }));
    await page.goto(origin + "/cards");
    const rows = page.locator("x-card");
    async function read(i) {
      const row = rows.nth(i);
      const link = row.locator("a");
      return { key: await row.getAttribute("data-id"), fields: {
        price: await link.textContent(), url: await link.getAttribute("href"),
        source: await row.locator("i").first().textContent(), legacy: null, private: null,
      } };
    }
    const first = await read(0), second = await read(1);
    assert.equal(first.fields.price, "$42");
    await page.locator("button").click();
    await page.locator("#ready").waitFor();
    const third = await read(0), conflict = await read(1);
    // Unsupported depth must fail instead of silently truncating a field.
    const collect = {
      collect: "x-card", keyAttr: "data-id", loadMore: "button", maxRounds: 1,
      stableMs: 150, timeoutMs: 2000,
      fields: {
        price: { selector: "a", shadow: true },
        url: { selector: "a", shadow: true, attr: "href", required: true, matchKeyAttr: "data-item" },
        source: { selector: "i", shadow: true }, legacy: { selector: "a" },
        private: { selector: "b", shadow: true },
      },
    };
    await rows.first().evaluate(row => {
      let root = row.shadowRoot;
      for (let i = 0; i < 128; i++) root = root.appendChild(document.createElement("div")).attachShadow({ mode: "open" });
    });
    await assert.rejects(perform(page, collect, origin, 3000));
    await context.close();
    const plan = parsePlan(Buffer.from(JSON.stringify({
      frames: true, pages: [
        { url: origin + "/cards", includeHtml: false, actions: [collect] },
        { url: origin + "/frame", includeHtml: false, actions: [{ ...collect, frame: "iframe" }] },
      ],
    })));
    const { pages } = JSON.parse(await runPlan(plan, slot));
    for (const { collections: [result] } of pages) {
      assert.deepEqual(result.rows, [first, second, third].map((row, i) => ({ ...row, conflicted: i === 1 })));
      assert.deepEqual(result.conflicts, [conflict]);
      assert.equal(result.url, origin + "/cards");
    }
  } finally {
    await slot.close();
    server.close();
  }
});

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

test("recheck the original pane after a duplicate window before taking another step", async t => {
  let now = 0;
  t.mock.method(performance, "now", () => now);
  const origin = "http://127.0.0.1";
  const url = origin + "/";
  globalThis.document = {};
  globalThis.location = { href: url };
  t.after(() => { delete globalThis.document; delete globalThis.location; });

  async function walk(height, refresh, expected, maxRounds = 3) {
    let disposed = false;
    const steps = [];
    let pane = {
      isConnected: true, clientHeight: 200, scrollHeight: height, scrollTop: 0,
      scrollTo({ top }) {
        steps.push(top);
        this.scrollTop = Math.min(top, this.scrollHeight - this.clientHeight);
      },
    };
    const page = {
      url: () => url, mainFrame() {}, on() {}, off() {},
      evaluateHandle: (fn, arg) => ({ ...fn(arg), dispose() { disposed = true; } }),
      locator: css => css === "css=#pane"
        ? { evaluateAll: (fn, arg) => fn([pane], arg) }
        : { evaluateAll: () => ({ values: [pane.scrollTop > 200 ? "B" : "A"], truncated: false }) },
      waitForTimeout(ms) {
        now += ms;
        if (steps.length === 1 && refresh) {
          pane = refresh(pane);
          refresh = null;
        }
      },
    };
    const run = perform(page, {
      collect: "p", scroll: true, scrollBy: 200, scrollContainer: "#pane",
      stableMs: 50, timeoutMs: 250, limit: 2, maxRounds,
    }, origin, 3000);
    if (expected === "reject") await assert.rejects(run);
    else {
      const result = await run;
      assert.equal(result.stopReason, expected);
      assert.deepEqual(result.values, expected === "limit" ? ["A", "B"] : ["A"]);
      assert.equal(result.rounds, steps.length);
    }
    assert.deepEqual(steps, expected === "limit" ? [200, 400] : [200]);
    assert.equal(disposed, true);
  }
  const grow = pane => Object.assign(pane, { scrollHeight: 600 });
  await walk(400, grow, "limit");
  await walk(400, grow, "max-rounds", 1);
  await walk(200, grow, "no-new-values"); // The step never moved.
  await walk(600, pane => Object.assign(pane, { scrollHeight: 400 }), "no-new-values");
  await walk(600, pane => Object.assign(pane, { scrollTop: 0 }), "no-new-values");
  await walk(600, pane => Object.assign(pane, { isConnected: false }), "reject");
  await walk(600, pane => ({ ...pane }), "reject"); // Same selector, different element.
});

test("a late extension at the old bottom reveals another row in the document and a pane", async () => {
  const origin = "http://127.0.0.1";
  const slot = new BrowserSlot();
  try {
    const context = await newContext(await slot.acquire(15000));
    const page = await context.newPage();
    for (const pane of [false, true]) {
      const url = origin + (pane ? "/pane" : "/document");
      const body = `<!doctype html>
        <style>
          body { margin:0 }
          #pane { ${pane ? "height:180px;overflow:auto" : ""} }
          main { height:calc(${pane ? "180px" : "100vh"} + 200px) }
          p { margin:0;position:sticky;top:0 }
        </style>
        <section id="pane"><main><p>A</p></main></section>
        <script>
          const view = ${pane ? 'document.querySelector("#pane")' : "window"};
          view.onscroll = () => {
            const list = document.querySelector("main");
            if (!list.style.height) list.style.height = list.offsetHeight + 200 + "px";
            else list.querySelector("p").textContent = "B";
          };
        </script>`;
      await page.route(url, route => route.fulfill({ contentType: "text/html", body }));
      await page.goto(url);
      const result = await perform(page, {
        collect: "p", scroll: true, scrollBy: 200, ...(pane ? { scrollContainer: "#pane" } : {}),
        limit: 2, stableMs: 80, timeoutMs: 1500,
      }, origin, 3000);
      assert.deepEqual(result, { url, values: ["A", "B"], rounds: 2, stopReason: "limit" });
    }
    await context.close();
  } finally {
    await slot.close();
  }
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
      url: origin + path, includeHtml: false, actions: [{ ...action, timeoutMs: 1500, ...options }],
    });
    const pane = { scrollBy: 200, scrollContainer: "#pane" };
    // Each unchanged window deliberately consumes its round timeout.
    // Give the independent walks separate plan deadlines so an earlier
    // walk cannot spend the frame or staged-update budget on a busy host.
    async function walk(...pages) {
      const plan = parsePlan(Buffer.from(JSON.stringify({ frames: true, timeoutMs: 30000, pages })));
      const result = JSON.parse(await runPlan(plan, slot));
      return result.pages.map(p => p.collections[0]);
    }
    const [jump, outside, stepped] = await walk(
      spec("/", {}), spec("/pane", {}), spec("/", { scrollBy: 200 }),
    );
    const [nested, frame] = await walk(
      spec("/pane", { ...pane, scrollBy: 100 }), spec("/frame", { ...pane, frame: "iframe" }),
    );
    const [capped, limited, staged] = await walk(
      spec("/pane", { ...pane, scrollBy: 100, maxRounds: 1 }),
      spec("/pane", { ...pane, limit: 5 }),
      spec("/staged", { ...pane, collect: '#pane[aria-busy="false"] p', timeoutMs: 2500 }),
    );
    // No panel readiness selector. The old labels outlast stableMs on every scroll.
    const [matched] = await walk(spec("/staged", {
      ...pane, timeoutMs: 2500, limit: 8,
      fields: { name: { selector: "span", required: true, matchKeyAttr: "data-item" } },
    }));
    assert.deepEqual(matched.rows, expected);
    assert.deepEqual(matched.conflicts, []);
    assert.equal(matched.stopReason, "limit");
    assert.equal(matched.rounds, 3);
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

test("a pre-click change restarts stability even if the old price returns", async ({ mock }) => {
  let now = 0, checking = false, clicked;
  mock.method(performance, "now", () => now);
  const origin = "http://127.0.0.1";
  const button = {
    count: () => 1, isVisible: () => true,
    isEnabled() { checking = true; return true; },
    click() { clicked = now; },
  };
  const rows = {
    evaluateAll() {
      // At 150 the control check catches an incomplete row. The old price
      // reappears at 200, followed by a correction at 250.
      const price = checking && now === 150 ? null : now < 250 ? "10" : "12";
      const row = clicked === undefined ? ["A", price] : ["B", "30"];
      return { values: [row], truncated: false };
    },
  };
  const page = {
    url: () => origin + "/", mainFrame() {}, on() {}, off() {},
    locator: css => css === "css=button" ? button : rows,
    waitForTimeout(ms) { now += ms; },
  };
  const result = await perform(page, {
    collect: "p", loadMore: "button", keyAttr: "data-id", fields: { price: { required: true } },
    stableMs: 150, timeoutMs: 600, maxRounds: 1,
  }, origin, 3000);
  assert.equal(clicked, 400);
  assert.deepEqual(result.conflicts, [{ key: "A", fields: { price: "12" } }]);
  assert.equal(result.rows[0].conflicted, true);
  assert.equal(result.rows[1].key, "B");
});

test("required fields wait for one nonblank value in every row before a click", async () => {
  const origin = "http://127.0.0.1";
  const price = { selector: "i", required: true };
  const base = {
    collect: "article", keyAttr: "data-id", loadMore: "button",
    fields: { price }, stableMs: 35, timeoutMs: 240,
  };
  validate(base, origin);
  for (const required of [null, 1, "yes", {}]) {
    assert.throws(() => validate({ ...base, fields: { price: { required } } }, origin));
  }
  const schema = sessionTool.inputSchema.properties.fields.additionalProperties;
  assert.equal(schema.properties.required.type, "boolean");
  const slot = new BrowserSlot();
  try {
    const context = await newContext(await slot.acquire(15000));
    const page = await context.newPage();
    await page.route(origin + "/", route => route.fulfill({ contentType: "text/html", body:
      '<article data-id="A"><i>42</i></article><article data-id="B"><i>30</i><i>15</i></article>' +
      '<button onclick="this.textContent = 1">0</button>' }));
    await page.goto(origin);
    const row = page.locator("article").last();
    const read = (options = {}) => perform(page, { ...base, ...options }, origin, 2000);
    // Playwright rejects a strict locator with the old and current prices.
    await assert.rejects(row.locator("i").textContent({ timeout: 5000 }), /strict mode violation/);
    const legacy = await read({ timeoutMs: 2500, limit: 2, fields: { price: { selector: "i" } } });
    assert.equal(legacy.rows[1].fields.price, "30");
    await assert.rejects(read());
    const matched = { price: { ...price, matchKeyAttr: "data-item" } };
    await page.locator("i").first().evaluate(el => el.dataset.item = "A");
    await row.evaluate(el => el.innerHTML = '<i data-item="A">42</i>');
    // A single nonblank price passes required:true even when it belongs to A.
    const stale = await read({ timeoutMs: 2500, limit: 2 });
    assert.deepEqual(stale.rows[1], { key: "B", fields: { price: "42" }, conflicted: false });
    for (const marker of ["A", "b", "B ", null]) {
      await row.locator("i").evaluate((el, value) => {
        if (value === null) el.removeAttribute("data-item");
        else el.dataset.item = value;
      }, marker);
      await assert.rejects(read({ fields: matched }));
    }
    await row.evaluate(el => el.innerHTML = "<i> </i>");
    await assert.rejects(read());
    await row.evaluate(el => el.innerHTML = "");
    await assert.rejects(read());
    await assert.rejects(read({ fields: { sku: { attr: "data-sku", required: true } } }));
    await row.evaluate(el => {
      el.innerHTML = "<i>30</i>";
      el.attachShadow({ mode: "open" }).innerHTML = "<i>15</i>";
    });
    const fields = { price: { ...price, shadow: true } };
    await assert.rejects(read({ fields }));
    assert.equal(await page.locator("button").textContent(), "0");
    await row.evaluate(el => setTimeout(() => el.replaceChildren(), 220));
    const result = await read({ fields, timeoutMs: 2500, limit: 2 });
    assert.equal(result.stopReason, "limit");
    assert.deepEqual(result.conflicts, []);
    assert.deepEqual(result.rows.map(r => r.fields.price), ["42", await row.locator("i").textContent()]);
    assert.equal(result.rows[1].fields.price, "15");
    await context.close();
  } finally {
    await slot.close();
  }
});
