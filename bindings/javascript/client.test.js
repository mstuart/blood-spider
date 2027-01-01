import { strict as assert } from "node:assert";
import { ChildProcess, execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { unwatchFile, watchFile } from "node:fs";
import { mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { PassThrough } from "node:stream";
import { test } from "node:test";
import { setTimeout as delay } from "node:timers/promises";
import { Spider, SpiderError } from "./index.js";
import "./crawl-cases.js";

const story =
  "<h1>News</h1><article><p>The ferry will leave West Pier at 21:30 on Fridays from July.</p></article>";
const links = "<a href='a'>α</a>\n<a href='a'>b</a><a>skip</a>";
const large = "<a href='x'>a</a>".repeat(1001);
const spider = new Spider();

test("collections include short links and keep empty page positions", async () => {
  const html = "<nav>Home</nav><main><ul><li><a>北</a></li><li>West</li></ul></main>";
  const listing = { text: "北\n\nWest", blocks: 2, region: "main" };
  assert.deepEqual(await spider.collection(html), listing);
  const pages = ["<nav>Home</nav>", "<div>".repeat(1025), "<p>East</p>", html];
  assert.deepEqual(await spider.collectionMany(pages), [
    { ok: false, value: { text: "", blocks: 0, region: "document" } },
    { ok: false, error: "limit" },
    { ok: true, value: { text: "East", blocks: 1, region: "document" } },
    { ok: true, value: listing },
  ]);
});

test("filterControls is opt-in for single pages and batches", async () => {
  const html = "<main><div class='filter-options'>Sizes</div><ul><li>North</li><li>North</li></ul></main>";
  const full = { text: "Sizes\n\nNorth\n\nNorth", blocks: 3, region: "main" };
  const kept = { text: "North\n\nNorth", blocks: 2, region: "main" };
  assert.deepEqual(await spider.collection(html), full);
  assert.deepEqual(await spider.collection(html, { filterControls: true }), kept);
  assert.deepEqual(await spider.collectionMany(["", html], { filterControls: true }), [
    { ok: false, value: { text: "", blocks: 0, region: "document" } },
    { ok: true, value: kept },
  ]);
  assert.deepEqual(await spider.collectionMany([html], { filterControls: false }), [
    { ok: true, value: full },
  ]);
  for (const options of [true, null, [], { filter_controls: true }, { filterControls: "false" }]) {
    await assert.rejects(spider.collectionMany([], options), TypeError);
  }
});

test("selectors preserve duplicates and continue after errors", async () => {
  const expected = [
    { ok: true, value: ["a", "a"] },
    { ok: false, error: "limit" },
    { ok: true, value: [] },
  ];
  assert.deepEqual(
    await spider.cssMany([links, large, ""], "a::attr(href)"),
    expected,
  );
  assert.deepEqual(
    await spider.xpathMany([links, large, ""], "//a/@href"),
    expected,
  );
  assert.deepEqual(await spider.xpath(links, "//a/@href"), ["a", "a"]);
  assert.deepEqual(await spider.css(links, "a"), ["α", "b", "skip"]);
  assert.deepEqual(await spider.cssMany([], "a"), []);
  assert.deepEqual(await spider.links(links, "https://example.org/news/"), [
    "https://example.org/news/a",
  ]);
});

test("archive links use a separate origin and base for each page", async () => {
  const html = '<a href="next#top">東京</a>\n<a href="next">again</a><a href="https://a.test/special">A</a>';
  const pages = ["https://a.test/docs/", "offline", "https://b.test/news/"].map(url => ({ url, html }));
  pages.push({ url: "https://b.test/", html: "" });
  assert.deepEqual(await spider.archiveLinks(pages.values()), [
    { ok: true, value: ["https://a.test/docs/next", "https://a.test/special"] },
    { ok: false, error: "invalid_url" },
    { ok: true, value: ["https://b.test/news/next"] },
    { ok: true, value: [] },
  ]);
  assert.deepEqual(await spider.archiveLinks([]), []);
  for (const invalid of [html, { html }, { ...pages[0], id: 1 }, { ...pages[0], html: null }]) {
    await assert.rejects(spider.archiveLinks([invalid]), TypeError);
  }
  await assert.rejects(spider.linksMany(pages, "https://a.test/"), TypeError);
  const large = { url: "https://a.test/", html: "x".repeat(4 * 1024 ** 2 - 2) };
  await assert.rejects(spider.archiveLinks([large]), /4 MiB/);
});

test("selector repair is opt-in and retains empty and rejected pages", async () => {
  const html = "<li data-id=A data-id=B>Oak";
  const many = "<li data-id=x>Hi</li>".repeat(1001);
  const repair = { repairHtml: true };
  for (const [mode, selector] of [["css", "li::attr(data-id)"], ["xpath", "//li/@data-id"]]) {
    assert.deepEqual(await spider[mode](html, selector), ["B"]);
    assert.deepEqual(await spider[mode](html, selector, { repairHtml: false }), ["B"]);
    assert.deepEqual(await spider[mode](html, selector, repair), ["A"]);
    const batch = (pages, arg, options) => spider[mode + "Many"](pages, arg, options);
    assert.deepEqual(await batch(["", many, html], selector, repair), [
      { ok: true, value: [] },
      { ok: false, error: "limit" },
      { ok: true, value: ["A"] },
    ]);
    await assert.rejects(spider[mode](many, selector, repair), /limit/);
    for (const arg of [" ", "a\0", "--repair-html"]) {
      await assert.rejects(batch([], arg, repair), TypeError);
    }
    for (const options of [true, null, [], { main: true }, { repairHtml: 1 }]) {
      await assert.rejects(batch([], selector, options), TypeError);
    }
  }
});

const proseHtml = "<nav>Home</nav><main><article><p>The ferry leaves the <strong>east pier</strong> every half hour.</p></article></main>";
const plain = "The ferry leaves the east pier every half hour.";
const formatted = "The ferry leaves the **east pier** every half hour.\n";

test("prose keeps plain text and Markdown distinct in batches and sessions", async () => {
  const deep = "<div>".repeat(1025);
  const pages = ["<nav>Menu</nav>", deep, proseHtml];
  assert.equal(await spider.prose(proseHtml), plain);
  for (const markdown of [false, true]) {
    const options = { markdown };
    const value = markdown ? formatted : plain;
    const expected = [{ ok: false, value: "" }, { ok: false, error: "limit" }, { ok: true, value }];
    assert.deepEqual(await spider.proseMany(pages, options), expected);
    const session = spider.proseSession(options);
    options.markdown = !markdown;
    try {
      assert.equal(await session.prose(""), "");
      await assert.rejects(session.prose(deep), /limit/);
      assert.deepEqual(await session.proseMany(pages), expected);
      assert.equal(await session.prose(proseHtml), value);
    } finally {
      await session.close();
    }
    await assert.rejects(session.prose(proseHtml), /closed/);
  }
});

test("largeFile applies only to selected offline readers and retains the encoded limit", async () => {
  const html = proseHtml + " ".repeat(2 * 1024 ** 2);
  const large = { largeFile: true };
  assert.deepEqual(await spider.proseMany([html], { largeFile: false }), [{ ok: false, error: "limit" }]);
  assert.equal(await spider.prose(html, large), plain);
  assert.equal(await spider.prose(html, { ...large, markdown: true }), formatted);
  assert.equal((await spider.article(html, large)).text, plain);
  assert.equal((await spider.collection(html, { ...large, filterControls: true })).text, plain);
  assert.equal(await spider.markdown(html, { ...large, main: true }), formatted);
  const oversized = "\n".repeat(2 * 1024 ** 2);
  await assert.rejects(spider.article(oversized, large), /4 MiB/);
  for (const read of ["markdown", "prose"]) {
    const session = read === "markdown"
      ? spider.markdownSession({ ...large, main: true })
      : spider.proseSession({ ...large, markdown: true });
    try {
      await assert.rejects(session[read](oversized), /4 MiB/);
      assert.equal(await session[read](html), formatted);
    } finally {
      await session.close();
    }
  }
});

test("reader options reject invalid flags before starting Spider", async () => {
  const offline = new Spider({ binary: "/missing/spider" });
  for (const options of [null, [], true, { largeFile: "true" }, { large_file: true }, { unknown: false }]) {
    await assert.rejects(offline.articleMany([], options), TypeError);
    await assert.rejects(offline.collectionMany([], options), TypeError);
    await assert.rejects(offline.proseMany([], options), TypeError);
    await assert.rejects(offline.markdownMany([], options), TypeError);
    assert.throws(() => offline.proseSession(options), TypeError);
    assert.throws(() => offline.markdownSession(options), TypeError);
  }
  await assert.rejects(offline.prose("", { main: true }), TypeError);
  await assert.rejects(offline.article("", { markdown: true }), TypeError);
  assert.throws(() => offline.proseSession({ markdown: 1 }), TypeError);
  await assert.rejects(offline.css("", "p", { largeFile: true }), TypeError);
});

test("prose rejects missing, conflicting, or incorrectly typed output", async (t) => {
  const client = await stubClient(t, 'lines.on("line", line => console.log(JSON.parse(line)));');
  for (const bad of [
    '{"ok":true,"markdown":"wrong format"}',
    '{"ok":true,"text":"one","markdown":"two"}',
    '{"ok":true,"text":"one","text":"two"}',
    '{"ok":true,"text":42}',
    '{"ok":true,"text":""}',
  ]) {
    await assert.rejects(client.prose(bad), /Invalid prose reply/);
  }
  const session = client.proseSession({ markdown: true });
  try {
    await assert.rejects(session.prose('{"ok":true,"text":"wrong format"}'), /Invalid prose reply/);
    await assert.rejects(session.prose(""), /closed/);
  } finally {
    await session.close();
  }
});

test("main Markdown keeps empty output distinct from rejected pages", async () => {
  const nav = "<nav>Home</nav>";
  const html = nav + "<main><h1>News</h1></main>";
  const deep = "<div>".repeat(1025);
  const main = { main: true };
  assert.equal(await spider.markdown(html, { main: false }), "Home\n\n# News\n");
  assert.equal(await spider.markdown(html, main), "# News\n");
  assert.equal(await spider.markdown(nav, main), "");
  assert.deepEqual(await spider.markdownMany([nav, deep, html], main), [
    { ok: false, value: "" },
    { ok: false, error: "limit" },
    { ok: true, value: "# News\n" },
  ]);
  await assert.rejects(spider.markdown(deep, main), /limit/);
  for (const options of [true, null, [], { repairHtml: true }, { main: "false" }]) {
    await assert.rejects(spider.markdownMany([], options), TypeError);
    assert.throws(() => spider.markdownSession(options), TypeError);
  }
});

test("Markdown validates focus before starting a worker", async () => {
  const offline = new Spider({ binary: "/missing/spider" });
  for (const [options, error] of [
    [{ focus: 1 }, { name: "TypeError", message: /focus/ }],
    [{ main: true, focus: true }, { name: "RangeError", message: /mutually exclusive/ }],
  ]) {
    await assert.rejects(offline.markdown("page", options), error);
    await assert.rejects(offline.markdownMany([], options), error);
    assert.throws(() => offline.markdownSession(options), error);
  }
  assert.throws(() => offline.proseSession({ focus: true }), TypeError);
});

test("Markdown focus selects the boarding table across pages, batches and sessions", async () => {
  const html = await readFile(new URL("../../examples/harbor-guide.html", import.meta.url), "utf8");
  const deep = "<div>".repeat(1025);
  const focus = { focus: true };
  assert.match(await spider.markdown(html, { main: true, focus: false }), /More trips/);
  const value = await spider.markdown(html, focus);
  assert.match(value, /Fish market \| West Pier/);
  assert.doesNotMatch(value, /More trips/);
  await assert.rejects(spider.markdown(deep, focus), { name: "SpiderError", pageError: "limit" });
  const pages = ["", deep, html];
  const expected = [{ ok: false, value: "" }, { ok: false, error: "limit" }, { ok: true, value }];
  assert.deepEqual(await spider.markdownMany(pages, focus), expected);
  const options = { main: false, focus: true, largeFile: true };
  const session = spider.markdownSession(options);
  options.focus = false;
  try {
    assert.deepEqual(await session.markdownMany(pages), expected);
    assert.equal(await session.markdown(html + " ".repeat(2 * 1024 ** 2)), value);
  } finally {
    await session.close();
  }
});

test("Markdown sessions keep the selected mode across empty and rejected pages", async () => {
  const nav = "<nav>Menu</nav>";
  const html = nav + "<main><h2>Café</h2></main>";
  const deep = "<div>".repeat(1025);
  const options = { main: true };
  const session = spider.markdownSession(options);
  options.main = false;
  try {
    assert.deepEqual(await session.markdownMany([]), []);
    await assert.rejects(session.markdownMany([html, null]), TypeError);
    assert.equal(await session.markdown(nav), "");
    await assert.rejects(session.markdown(deep), /limit/);
    assert.deepEqual(await session.markdownMany(new Set([nav, deep, html])), [
      { ok: false, value: "" },
      { ok: false, error: "limit" },
      { ok: true, value: "## Café\n" },
    ]);
    assert.equal(await session.markdown(html), "## Café\n");
  } finally {
    await session.close();
  }
  await assert.rejects(session.markdown(html), /closed/);
  const full = spider.markdownSession();
  try {
    assert.equal(await full.markdown(html), "Menu\n\n## Café\n");
  } finally {
    await full.close();
  }
});

test("readers retain empty results and handle simultaneous large writes and reads", async () => {
  const result = await spider.article(story);
  assert.equal(result.title, "News");
  assert.equal(result.blocks, 1);
  assert.deepEqual((await spider.articleMany(["", story]))[1], {
    ok: true,
    value: result,
  });
  assert.deepEqual(await spider.markdownMany(["", "<h1>News</h1>"]), [
    { ok: false, value: "" },
    { ok: true, value: "# News\n" },
  ]);
  assert.equal(
    await spider.markdown("https://example.invalid/"),
    "https://example.invalid/\n",
  );
  const text = "hello π ".repeat(20000);
  assert.deepEqual(
    await spider.markdownMany([text, text]),
    Array(2).fill({ ok: true, value: text.trimEnd() + "\n" }),
  );
});

test("invalid arguments and process errors reject the promise", async () => {
  await assert.rejects(spider.markdownMany("page"), TypeError);
  await assert.rejects(spider.css("html", "p\0"), TypeError);
  await assert.rejects(spider.markdown("\n".repeat(2097152)), RangeError);
  await assert.rejects(spider.css("x".repeat(1000000), "["), error =>
    error instanceof SpiderError && error.pageError === undefined);
  await assert.rejects(spider.css(large, "a"), {
    name: "SpiderError", message: /limit/, pageError: "limit",
  });
  await assert.rejects(
    new Spider({ binary: "/missing/spider" }).markdown("x"),
    /ENOENT/,
  );
});

test("spawn failures reject batches, sessions and crawls without crashing Node", () => {
  const script = fileURLToPath(new URL("./spawn-cases.js", import.meta.url));
  // Limit descriptors only in the disposable child, before it starts Node.
  if (process.platform === "win32") {
    execFileSync(process.execPath, [script], { timeout: 10000 });
  } else {
    execFileSync("/bin/sh", ["-c", 'ulimit -n 64 && exec "$@"', "sh",
      process.execPath, script, "--exhaust-fds"], { timeout: 10000 });
  }
});

test("malformed child output is rejected", {
  skip: !process.env.SPIDER_BAD_BIN,
}, async () => {
  const bad = new Spider({ binary: process.env.SPIDER_BAD_BIN });
  await assert.rejects(bad.css("x", "a"), /Invalid css reply/);
  await assert.rejects(bad.css("newline-flood", "a"), /newline-terminated/);
  const held = new Spider({ binary: process.env.SPIDER_BAD_BIN, timeoutMs: 500 });
  await assert.rejects(held.css("held-open", "a"), /timed out/);
  for (const page of [
    "overcount", "undercount", "region", "empty-ok",
    "nonempty-failed", "empty-main", "empty-block", "single-lf",
  ]) {
    await assert.rejects(bad.collection(page), /Invalid collection reply/, page);
  }
  await assert.rejects(bad.collection("overcount", { filterControls: true }), /Invalid collection reply/);
});

test("unrequested recovery ends the session", {
  skip: !process.env.SPIDER_BAD_BIN,
}, async () => {
  const bad = new Spider({ binary: process.env.SPIDER_BAD_BIN });
  for (const rule of [{ schema: "s" }, { baseline: "b" }, { memory: "--recover-at" }]) {
    await assert.rejects(bad.extract("changed", rule), /Invalid extract reply/);
    await assert.rejects(bad.extractLines(["changed"], rule), /Invalid extract reply/);
    const session = bad.extractSession(rule);
    try {
      assert.equal((await session.extract("old"))[0].data.fare, 42);
      await assert.rejects(session.extract("changed"), /Invalid extract reply/);
      await assert.rejects(session.extract("old"), /closed/);
    } finally {
      await session.close();
    }
  }
});

test("the deadline kills a stalled command", {
  skip: !process.env.SPIDER_SLOW_BIN,
}, async () => {
  const slow = new Spider({
    binary: process.env.SPIDER_SLOW_BIN,
    timeoutMs: 50,
  });
  await assert.rejects(slow.article("x"), /timed out/);
});

test("typed rows distinguish missing rows from review", async (t) => {
  const dir = await mkdtemp(join(tmpdir(), "spider client "));
  t.after(() => rm(dir, { recursive: true, force: true }));
  const schema = join(dir, "fares.json");
  await writeFile(schema, JSON.stringify({
    rows: "div", fields: [{ name: "fare", css: "b", type: "integer" }],
  }));
  const pages = ["<div><b>42</b></div>", "", "<div><b>wrong</b></div>"];
  const [good, rejected, review] = await spider.extractMany(pages, { schema });
  assert.equal(good.ok, true);
  assert.deepEqual(good.value[0].data, { fare: 42 });
  assert.deepEqual(await spider.extract(pages[0], { schema }), good.value);
  assert.deepEqual(rejected, { ok: false, error: "no_rows" });
  assert.equal(review.ok, false);
  assert.deepEqual(review.value[0].data, { fare: null });
  assert.deepEqual(review.value[0].status, { fare: "invalid" });
  await assert.rejects(spider.extract("<div><b>9007199254740993</b></div>", { schema }), SpiderError);
  for (const options of [{}, { schema, baseline: "b" }, { schema, recoverAt: 75 },
    { baseline: "b", recoverAt: 110 }, { schema, recover: true }]) {
    await assert.rejects(spider.extract("x", options), /Expected|Provide|Recovery/);
  }
});

test("extraction lines preserve native numbers, review rows and page errors in order", async t => {
  const dir = await mkdtemp(join(tmpdir(), "spider lines "));
  t.after(() => rm(dir, { recursive: true, force: true }));
  const schema = join(dir, "prices.json");
  await writeFile(schema, JSON.stringify({
    rows: "div", fields: [{ name: "price", css: "b", type: "number" }],
  }));
  const prices = ["123456789012345.68", "123456789012345.69", "9007199254740993", "29.00"];
  const pages = prices.map(price => `<div><b>${price}</b></div>`);
  pages.push("", "<div><b>wrong</b></div>");
  const expected = prices.map(price =>
    `{"ok":true,"rows":[{"key":"0","ok":true,"data":{"price":${price}},"status":{"price":"ok"}}]}`);
  expected.push('{"ok":false,"error":"no_rows"}',
    '{"ok":false,"rows":[{"key":"0","ok":false,"data":{"price":null},"status":{"price":"invalid"}}]}');
  assert.deepEqual(await spider.extractLines(new Set(pages), { schema }), expected);
  assert.deepEqual(await spider.extractLines([], { schema }), []);
  await assert.rejects(spider.extractLines([], { schema, recoverAt: 75 }), RangeError);
  await assert.rejects(spider.extractMany(pages, { schema }), /Invalid extract reply for page 3/);

  const session = spider.extractSession({ schema });
  try {
    await assert.rejects(session.extractLines(Array(1001).fill("")), RangeError);
    const pending = session.extractLines(pages);
    await assert.rejects(session.extractLines([]), /busy/);
    assert.deepEqual(await pending, expected);
    assert.equal((await session.extract(pages[3]))[0].data.price, 29);
  } finally {
    await session.close();
  }
  await assert.rejects(session.extractLines([]), /closed/);
});

test("approved layouts keep verified values and withhold candidates", async (t) => {
  const dir = await mkdtemp(join(tmpdir(), "spider memory "));
  t.after(() => rm(dir, { recursive: true, force: true }));
  const examples = fileURLToPath(new URL("../../examples/memory/", import.meta.url));
  const changed = await readFile(join(examples, "changed.html"), "utf8");
  const memory = join(dir, "approved layouts.json");
  const snapshots = ["first", "second"].map((name) => {
    const path = join(dir, name + ".json");
    execFileSync(spider.binary, [
      "record", join(examples, name + ".html"), "--schema", join(examples, name + ".json"),
      "--output", path,
    ], { timeout: 15000 });
    return path;
  });
  execFileSync(spider.binary, ["learn", ...snapshots, "--approve", "--output", memory], { timeout: 15000 });
  const saved = await readFile(memory);
  const strict = await spider.extract(changed, { memory });
  assert.deepEqual(strict.map((row) => row.data.price), [null, 19]);
  assert.equal(strict[0].status.price, "candidate");
  assert.deepEqual(await spider.extract(changed, { memory, recoverAt: 89 }), strict);
  const [missing, recovered, unknown] = await spider.extractMany(
    ["", changed, changed.replace('"A"', '"C"')], { memory, recoverAt: 88 },
  );
  assert.deepEqual(missing, { ok: false, error: "no_rows" });
  assert.deepEqual(unknown, { ok: false, error: "invalid_key" });
  assert.equal(recovered.ok, true);
  assert.deepEqual(recovered.value.map((row) => row.data.price), [14, 19]);
  assert.deepEqual(recovered.value.map((row) => row.status.price), ["recovered", "ok"]);
  const session = spider.extractSession({ memory, recoverAt: 88 });
  try {
    assert.deepEqual(await session.extractMany([changed, ""]), [recovered, missing]);
    const [line] = await session.extractLines([changed]);
    assert.deepEqual(JSON.parse(line), { ok: true, rows: recovered.value });
  } finally {
    await session.close();
  }
  assert.deepEqual(await readFile(memory), saved);
});

test("memory must be the only source and recovery requires a valid threshold", async () => {
  const memory = "m";
  await assert.rejects(spider.extractMany(Array(1001).fill(""), { memory }), RangeError);
  for (const options of [
    { memory: "" }, { memory: "m\0" }, { memory: null }, { memory, schema: "s" },
    { memory, baseline: "b" }, { memory, schema: "s", baseline: "b" },
  ]) {
    await assert.rejects(spider.extract("x", options), TypeError);
  }
  for (const recoverAt of [74, 101, 88.5, "88"]) {
    await assert.rejects(spider.extract("x", { memory, recoverAt }), RangeError);
  }
});

test("sessions pin the loaded schema, survive page failures and serialize calls", async (t) => {
  const dir = await mkdtemp(join(tmpdir(), "spider session "));
  t.after(() => rm(dir, { recursive: true, force: true }));
  const schema = join(dir, "fares.json");
  const rules = (css) => JSON.stringify({
    rows: "div", fields: [{ name: "fare", css, type: "integer" }],
  });
  await writeFile(schema, rules("b"));
  const page = "<div><b>42</b><i>99</i></div>";
  const invalid = "<div><b>invalid</b></div>";
  const expected = await spider.extractMany([page, "", invalid], { schema });
  assert.throws(() => spider.extractSession({ schema, recoverAt: 75 }), RangeError);
  assert.throws(() => spider.extractSession({ schema, memory: "m" }), TypeError);
  const session = spider.extractSession({ schema });
  try {
    await assert.rejects(session.extractMany(page), TypeError);
    await assert.rejects(session.extractMany(Array(1001).fill("")), RangeError);
    await assert.rejects(session.extract("\n".repeat(2097152)), RangeError);
    assert.deepEqual(await session.extractMany([]), []);
    const first = session.extract(page);
    await assert.rejects(session.extractMany([]), /busy/);
    await assert.rejects(session.close(), /busy/);
    assert.deepEqual(await first, expected[0].value);
    await writeFile(schema, rules("i"));
    await assert.rejects(session.extract(""), /no_rows/);
    assert.deepEqual(await session.extract(page), expected[0].value);
    assert.deepEqual(await session.extractMany(new Set([page, "", invalid])), expected);
  } finally {
    await session.close();
  }
  await session.close();
  await assert.rejects(session.extract(page), /closed/);
  const fresh = spider.extractSession({ schema });
  try {
    assert.equal((await fresh.extract(page))[0].data.fare, 99);
  } finally {
    await fresh.close();
  }
});

test("sessions drain large replies while writing and reject unsafe values", async (t) => {
  const dir = await mkdtemp(join(tmpdir(), "spider session "));
  t.after(() => rm(dir, { recursive: true, force: true }));
  const schema = join(dir, "payload.json");
  await writeFile(schema, JSON.stringify({
    rows: "div", fields: [{ name: "text", css: "b" }, { name: "id", css: "i", type: "integer" }],
  }));
  const session = spider.extractSession({ schema });
  try {
    const text = "東京🎵".repeat(300);
    const pages = Array(160).fill(`<div><b>${text}</b><i>12</i></div>`);
    const results = await session.extractMany(pages);
    assert.equal(results.length, pages.length);
    for (const result of results) assert.equal(result.value[0].data.text, text);
    await assert.rejects(session.extract("<div><b>x</b><i>9007199254740993</i></div>"), /Invalid extract reply/);
    await assert.rejects(session.extract(""), /closed/);
  } finally {
    await session.close();
  }
});

async function stubClient(t, body, timeoutMs = 3000) {
  const dir = await mkdtemp(join(tmpdir(), "stub spider "));
  t.after(() => rm(dir, { recursive: true, force: true }));
  const binary = join(dir, "spider.cjs");
  await writeFile(binary, `#!/usr/bin/env node
const lines = require("node:readline").createInterface({input: process.stdin});
const ok = '{"ok":true,"rows":[{"ok":true,"key":"1","data":{"name":"北"},"status":{"name":"ok"}}]}';
const bad = '{"ok":false,"error":"no_rows"}';
${body}\n`, { mode: 0o700 });
  return new Spider({ binary, timeoutMs });
}

async function stubSession(t, body, timeoutMs) {
  return (await stubClient(t, body, timeoutMs)).extractSession({ schema: "stub" });
}

function mockBatch(t, reply) {
  t.mock.method(ChildProcess.prototype, "spawn", function () {
    this.stdio = [new PassThrough(), new PassThrough(), new PassThrough()];
    [this.stdin, this.stdout, this.stderr] = this.stdio;
    this.stdin.once("finish", () => reply(this));
  });
  return new Spider({ binary: "stub" });
}

for (const overflow of [null, "stdout", "stderr"]) {
  const scenario = overflow ? `reject one extra ${overflow} byte` : "allow 64 MiB on each pipe";
  test(`one-shot batches ${scenario} and keep the first 512 diagnostic bytes`, async t => {
    // Reuse one chunk and exit with a command error to avoid copying or parsing 64 MiB.
    const chunk = Buffer.alloc(1024 ** 2, ".");
    const prefix = "π".repeat(256);
    Buffer.from(prefix).copy(chunk);
    const client = mockBatch(t, child => {
      for (let i = 0; i < 64; ++i) {
        child.stdout.write(chunk);
        child.stderr.write(chunk.subarray(0, 3)); // Split a UTF-8 character.
        child.stderr.write(chunk.subarray(3));
      }
      if (overflow) child[overflow].write("!");
      child.emit("close", 2, null);
    });
    const code = overflow ? "ERR_CHILD_PROCESS_STDIO_MAXBUFFER" : 2;
    await assert.rejects(client.markdown("x"), error => {
      assert(error instanceof SpiderError);
      assert.equal(error.message, `Spider batch markdown failed (${code}) ${prefix}`);
      assert.equal(error.cause.code, code);
      if (overflow) {
        assert(error.cause instanceof RangeError);
        assert.equal(error.cause.message, `${overflow} maxBuffer length exceeded`);
      }
      return true;
    });
  });
}

for (const [stream, code] of [["stdout", 0], ["stderr", 0], ["stdin", 0], ["stdin", 1], ["stdin", 2]]) {
  test(`one-shot batches handle ${stream} failure with exit code ${code}`, async t => {
    const failure = Object.assign(new Error("pipe failure"), { code: stream === "stdin" ? "EPIPE" : "EIO" });
    const client = mockBatch(t, child => {
      child.stderr.write("invalid schema");
      child[stream].emit("error", failure);
      child.emit("close", code, null);
    });
    const request = client.extract("x", { schema: "stub" });
    if (code === 2) {
      // A CLI option error takes precedence over an early close of stdin.
      await assert.rejects(request, {
        name: "SpiderError", message: "Spider batch extract failed (2) invalid schema",
      });
    } else {
      await assert.rejects(request, { name: "SpiderError", cause: failure });
    }
  });
}

test("archive sessions resolve each page against its own URL across calls", async () => {
  const html = '<a href="next#top">東京</a><a href="https://a.test/more">More</a>';
  const pages = ["https://a.test/docs/", "offline", "https://b.test/"].map(url => ({ url, html }));
  const expected = await spider.archiveLinks(pages);
  const session = spider.archiveSession();
  try {
    assert.deepEqual(await session.archiveLinks([]), []);
    const one = session.links(html, pages[0].url);
    await assert.rejects(session.archiveLinks([]), /busy/);
    assert.deepEqual(await one, expected[0].value);
    await assert.rejects(session.archiveLinks([pages[0], { html }]), TypeError);
    await assert.rejects(session.links(html, "offline"), {
      message: /invalid_url/, pageError: expected[1].error,
    });
    assert.deepEqual(await session.archiveLinks(new Set(pages)), expected);
    assert.deepEqual(await session.links(html, "https://b.test/"), ["https://b.test/next"]);
  } finally {
    await session.close();
  }
  await assert.rejects(session.archiveLinks([]), /closed/);
});

test("archive sessions reuse one worker and reject malformed link replies", async (t) => {
  const client = await stubClient(t, `
    if (process.argv.slice(2).join(" ") !== "batch links") process.exit(2);
    let count = 0;
    lines.on("line", line => {
      const { url } = JSON.parse(line);
      console.log(JSON.stringify({ ok: true, links: ++count < 3 ? [url + count] : [null] }));
    });
  `);
  const session = client.archiveSession();
  try {
    assert.deepEqual(await session.links("", "https://a.test/"), ["https://a.test/1"]);
    assert.deepEqual(await session.links("", "https://b.test/"), ["https://b.test/2"]);
    await assert.rejects(session.links("", "https://c.test/"), error => {
      assert.match(error.message, /Invalid links reply/);
      assert.equal(error.pageError, undefined);
      return true;
    });
    await assert.rejects(session.archiveLinks([]), /closed/);
  } finally {
    await session.close();
  }
});

test("duplicate JSON members reject the batch and end a session", async (t) => {
  const client = await stubClient(t, 'lines.on("line", line => console.log(JSON.parse(line)));');
  const rule = { schema: "stub" };
  await assert.rejects(client.css('{"ok":false,"ok":true,"values":[]}', "a"), /Invalid css reply/);
  const valid = '{"ok":true,"rows":[{"ok":true,"key":"A","data":{"fare":42},"status":{"fare":"ok"}}]}';
  const ambiguous = [
    valid.replace('"fare":42', '"fare":null,"f\\u0061re":42'),
    valid.replace('"fare":"ok"', '"fare":"drift","fare":"ok"'),
    valid.replace('"key":"A"', '"key":"B","key":"A"'),
  ];
  for (const frame of ambiguous) {
    await assert.rejects(client.extract(frame, rule), /Invalid extract reply for page 1/);
    await assert.rejects(client.extractLines([frame], rule), /Invalid extract reply for page 1/);
    const session = client.extractSession(rule);
    try {
      assert.equal((await session.extract(valid))[0].data.fare, 42);
      await assert.rejects(session.extractMany([valid, frame]), /Invalid extract reply for page 2/);
      await assert.rejects(session.extract(valid), /closed/);
    } finally {
      await session.close();
    }
  }
});

test("extraction lines still validate rows and the cumulative exit status", async t => {
  const client = await stubClient(t, 'lines.on("line", line => console.log(JSON.parse(line)));');
  const rule = { baseline: "stub" };
  const rejected = '{"ok":false,"error":"no_rows"}';
  await assert.rejects(client.extractLines([rejected], rule), /exit status/);
  const session = client.extractSession(rule);
  assert.deepEqual(await session.extractLines([rejected]), [rejected]);
  await assert.rejects(session.close(), /exit status/);

  const invalid = '{"ok":true,"rows":[{"ok":true,"key":"A","data":{"id":9007199254740993},"status":{"id":"recovered"}}]}';
  const broken = client.extractSession(rule);
  await assert.rejects(broken.extractLines([rejected, invalid]), /Invalid extract reply for page 2/);
  await assert.rejects(broken.extract("x"), /closed/);
  await broken.close();
});

test("separate objects can repeat names and values can contain JSON punctuation", async (t) => {
  const client = await stubClient(t, 'lines.on("line", line => console.log(JSON.parse(line)));');
  const field = 'rate:"北"';
  const value = '{"route":"North","time":"21:30"}\\';
  const rows = ["A", "B"].map((key) => ({
    ok: true, key, data: { [field]: value }, status: { [field]: "ok" },
  }));
  const frame = JSON.stringify({ ok: true, rows });
  assert.deepEqual(await client.extract(frame, { schema: "stub" }), rows);
});

test("close validates cumulative status, including an earlier rejection", async (t) => {
  const session = await stubSession(t, `
    lines.on("line", line => console.log(JSON.parse(line) ? ok : bad));
  `);
  assert.equal((await session.extract("one"))[0].data.name, "北");
  await assert.rejects(session.extract(""), /no_rows/);
  assert.equal((await session.extract("two"))[0].data.name, "北");
  const closing = session.close();
  assert.equal(session.close(), closing);
  await assert.rejects(closing, /exit status/);
  await assert.rejects(session.close(), /exit status/);
  const failed = await stubSession(t, `
    lines.on("line", () => console.log(ok));
    process.exitCode = 1;
  `);
  await failed.extract("one");
  await assert.rejects(failed.close(), /exit status/);
});

test("framing, protocol and process failures terminate the session", async (t) => {
  for (const [body, reason] of [
    ['console.log("{}")', /Invalid extract reply/],
    ['process.stdout.write(Buffer.from([255, 10]))', /Invalid UTF-8/],
    ['process.stdout.write(ok + "\\nextra")', /extra/],
    ['process.exit(0)', /unexpectedly/],
  ]) {
    const session = await stubSession(t, `lines.on("line", () => { ${body} });`);
    await assert.rejects(session.extract("one"), reason);
    await assert.rejects(session.extract("two"), /closed/);
    await session.close();
    await session.close();
  }
  const extra = await stubSession(t, `
    lines.on("line", () => console.log(ok));
    lines.on("close", () => console.log(ok));
  `);
  await extra.extract("one");
  await assert.rejects(extra.close(), /Unexpected Spider reply/);
  const missing = new Spider({ binary: "/missing/spider" }).extractSession({ schema: "stub" });
  await assert.rejects(missing.extract("one"), /ENOENT/);
  await missing.close();
});

for (const scenario of ["one-shot timeout", "session timeout", "shutdown timeout", "invalid reply"]) {
  test(`batch cleanup stops a wrapper's helper on ${scenario}`, {
    skip: process.platform === "win32",
  }, async t => {
    // A killed grandchild can remain a zombie. Check for continuing work
    // and bound the helper's lifetime even on failure.
    const helper = `
      const beat = () => require("node:fs").appendFileSync(process.argv[1], ".");
      beat();
      console.log("ready");
      setTimeout(() => process.exit(), 5000);
      setInterval(beat, 20);
    `;
    const client = await stubClient(t, `
      const helper = require("node:child_process").spawn(process.execPath,
        ["-e", ${JSON.stringify(helper)}, __filename + ".beats"]);
      helper.stdout.once("data", () => {
        if (${scenario === "invalid reply"}) console.log("{}");
        if (${scenario === "shutdown timeout"}) console.log(ok);
      });
    `, 10000);
    const path = client.binary + ".beats";
    // Allow both Node processes to start. Fire only the operation's deadline
    // once the helper is doing work, keeping the real timer as a backstop.
    async function expectTimeout(start) {
      const timers = t.mock.method(globalThis, "setTimeout");
      const pending = start();
      timers.mock.restore();
      const deadline = timers.mock.calls.find(call => call.arguments[1] === client.timeoutMs);
      assert.ok(deadline);
      let expired = false;
      watchFile(path, { interval: 20 }, stat => {
        if (expired || stat.size < 2) return;
        expired = true;
        clearTimeout(deadline.result);
        deadline.arguments[0]();
      });
      try {
        await assert.rejects(pending, /timed out/);
        assert.ok(expired, "helper must be active before the deadline");
      } finally {
        unwatchFile(path);
      }
    }
    const options = { schema: "stub" };
    if (scenario === "one-shot timeout") {
      await expectTimeout(() => client.extract("x", options));
    } else {
      const session = client.extractSession(options);
      if (scenario === "shutdown timeout") {
        await session.extract("x");
        await expectTimeout(() => session.close());
      } else {
        if (scenario === "invalid reply") {
          await assert.rejects(session.extract("x"), /Invalid extract reply/);
        } else {
          await expectTimeout(() => session.extract("x"));
        }
        await session.close();
      }
    }
    const beats = () => readFile(path, "utf8");
    const stopped = await beats();
    assert.ok(stopped.length > 0);
    await delay(150);
    assert.equal(await beats(), stopped);
  });
}

test("batch cleanup does not signal a reaped wrapper", { skip: process.platform === "win32" }, async t => {
  const kill = t.mock.method(process, "kill", () => true);
  const held = await stubClient(t, `
    lines.once("line", () => {
      require("node:child_process").spawn(process.execPath, ["-e", "setTimeout(() => {}, 1500)"],
        { stdio: "inherit" }).unref();
      console.log(ok);
    });
  `, 500);
  await assert.rejects(held.extract("x", { schema: "stub" }), /timed out/);
  const failed = await stubClient(t, `
    lines.once("line", () => {
      process.stderr.write("invalid schema", () => process.exit(2));
    });
  `);
  await assert.rejects(failed.extract("x", { schema: "stub" }), {
    name: "SpiderError", message: "Spider batch extract failed (2) invalid schema",
  });
  const session = failed.extractSession({ schema: "stub" });
  await assert.rejects(session.extract("x"), /exited unexpectedly/);
  await session.close();
  assert.equal(kill.mock.callCount(), 0);
});

test("session deadlines cover stalled requests and stalled shutdown", async (t) => {
  const stalled = await stubSession(t, 'setInterval(() => {}, 1000);', 100);
  await assert.rejects(stalled.extract("x"), /timed out/);
  await assert.rejects(stalled.extract("x"), /closed/);
  await stalled.close();
  await stalled.close();
  const stuck = await stubSession(t, 'setInterval(() => {}, 1000);', 100);
  await assert.rejects(stuck.close(), /timed out/);
  await assert.rejects(stuck.close(), /timed out/);
});

test("native JSON-LD preserves matches and reports rejected scripts", async () => {
  const html = '<script type="application/ld+json">{"offers":{"@type":"Offer","price":9.25}}</script>';
  const partial = '<script type="application/ld+json">bad</script>' + html;
  const options = { type: "Offer" };
  assert.equal((await spider.jsonld(html)).items[0].pointer, "");
  const pages = await spider.jsonldMany([html, partial, "", "x".repeat(2097153), html], options);
  assert.deepEqual(pages.map(page => page.ok), [true, false, false, false, true]);
  assert.deepEqual(pages[0], pages[4]);
  assert.deepEqual(pages[1].value, await spider.jsonld(partial, options));
  assert.equal(pages[1].value.items[0].pointer, "/offers");
  assert.deepEqual(pages[1].value.issues, [{ script: 1, reason: "invalid_json" }]);
  assert.deepEqual(pages[2].value, { scripts: 0, items: [], issues: [] });
  assert.deepEqual(pages[3], { ok: false, error: "limit" });
  const exact = html.replace("9.25", "1.23456789012345678900");
  const [line] = await spider.jsonldLines([exact], options);
  assert.ok(line.includes('"price":1.23456789012345678900'));
});

test("JSON-LD rejects invalid type filters before starting a worker", async () => {
  const offline = new Spider({ binary: "missing" });
  for (const type of [null, 5, "", " Offer", "X ", "--type", "a\0", "é".repeat(4097)]) {
    await assert.rejects(offline.jsonldMany([], { type }), TypeError);
    assert.throws(() => offline.jsonldSession({ type }), TypeError);
  }
  await assert.rejects(offline.jsonld("x", { typeName: "X" }), TypeError);
  await assert.rejects(offline.jsonldLines([], { type: "" }), TypeError);
});

test("JSON-LD protocol validates script positions, pointers, cumulative status and numbers", {
  skip: !process.env.SPIDER_JSONLD_BIN,
}, async () => {
  const client = new Spider({ binary: process.env.SPIDER_JSONLD_BIN });
  assert.equal((await client.jsonld("root")).items[0].pointer, "");
  assert.deepEqual(await client.jsonldMany([]), []);
  const pages = await client.jsonldMany(["good", "partial", "limit", "empty", "good"], { type: "Offer" });
  assert.deepEqual(pages.map(page => page.ok), [true, false, false, false, true]);
  assert.deepEqual(pages[0], pages[4]);
  assert.deepEqual(pages[1].value, {
    scripts: 2,
    items: [{ script: 2, pointer: "/a~1b/~0", value: { "@type": "Offer", price: 9.25, sku: "東京" } }],
    issues: [{ script: 1, reason: "invalid_json" }],
  });
  assert.deepEqual(pages[2], { ok: false, error: "limit" });
  assert.deepEqual(pages[3].value, { scripts: 0, items: [], issues: [] });
  await assert.rejects(client.jsonld("limit"), /limit/);
  const lines = await client.jsonldLines(["exact", "partial", "limit", "empty", "good"], { type: "Offer" });
  assert.equal(lines.length, 5);
  assert.equal(lines[0], '{"ok":true,"jsonld":{"scripts":1,"items":[{"script":1,"pointer":"",' +
    '"value":{"@type":"Offer","sku":123456789012345678901234567890,' +
    '"price":1.23456789012345678900,"quoted":"1.23456789012345678900",' +
    '"nested":[1e400,1e-400,-0,{"$serde_json::private::RawValue":"false"}]}}],"issues":[]}}');
  assert.deepEqual(JSON.parse(lines[1]), { ok: false, jsonld: pages[1].value });
  assert.deepEqual(JSON.parse(lines[2]), pages[2]);
  assert.deepEqual(JSON.parse(lines[3]), { ok: false, jsonld: pages[3].value });
  assert.deepEqual(JSON.parse(lines[4]), { ok: true, jsonld: pages[4].value });
  assert.deepEqual(await client.jsonldLines([]), []);
  await assert.rejects(client.jsonld("exact"), /Invalid jsonld reply/);
  for (const name of ["count", "pointer", "script", "duplicate", "value", "conflict", "reason",
    "oversize", "extra", "status", "unsafe", "wrong-exit", "missing"]) {
    await assert.rejects(client.jsonldMany([name]), SpiderError);
    if (name !== "unsafe") await assert.rejects(client.jsonldLines([name]), SpiderError);
  }
});

test("JSON-LD sessions keep one filter across typed and exact replies", async () => {
  const html = '<script type="application/ld+json">{"story":{"@type":"NewsArticle","score":9.2500}}</script>';
  const partial = '<script type="application/ld+json">bad</script>' + html;
  const session = spider.jsonldSession({ type: "NewsArticle" });
  try {
    assert.deepEqual(await session.jsonldMany([]), []);
    await assert.rejects(session.jsonldLines(Array(1001).fill(html)), RangeError);
    const pending = session.jsonldMany([partial, "", "x".repeat(2097153), html]);
    await assert.rejects(session.jsonldLines([html]), /busy/);
    const pages = await pending;
    assert.deepEqual(pages.map(page => page.ok), [false, false, false, true]);
    assert.deepEqual(pages[0].value, await session.jsonld(partial));
    assert.deepEqual(pages[0].value.issues, [{ script: 1, reason: "invalid_json" }]);
    assert.deepEqual(pages[1].value, { scripts: 0, items: [], issues: [] });
    assert.equal(pages[2].error, "limit");
    assert.ok((await session.jsonldLines([html]))[0].includes('"score":9.2500'));
    assert.equal((await session.jsonld(html)).items[0].pointer, "/story");
  } finally {
    await session.close();
  }
  await assert.rejects(session.jsonld(html), /closed/);
  const roots = spider.jsonldSession();
  try {
    assert.equal((await roots.jsonld(html)).items[0].pointer, "");
  } finally {
    await roots.close();
  }
});

test("JSON-LD sessions validate exact replies and check status across calls", {
  skip: !process.env.SPIDER_JSONLD_BIN,
}, async () => {
  const client = new Spider({ binary: process.env.SPIDER_JSONLD_BIN });
  const session = client.jsonldSession();
  try {
    const [line, rejected] = await session.jsonldLines(["exact", "limit"]);
    assert.ok(line.includes("1e400,1e-400,-0"));
    assert.equal(JSON.parse(rejected).error, "limit");
    assert.equal((await session.jsonld("after-failure")).scripts, 1);
  } finally {
    await session.close();
  }
  const single = client.jsonldSession();
  try {
    await assert.rejects(single.jsonld("limit"), /limit/);
    await single.jsonld("after-failure");
  } finally {
    await single.close();
  }
  for (const method of ["jsonldMany", "jsonldLines"]) {
    const broken = client.jsonldSession();
    await assert.rejects(broken[method](["root", "pointer"]), /page 2/);
    await assert.rejects(broken.jsonld("root"), /closed/);
    await broken.close();
  }
  const unsafe = client.jsonldSession();
  await assert.rejects(unsafe.jsonld("unsafe"), /Invalid jsonld reply/);
  await assert.rejects(unsafe.jsonldLines(["root"]), /closed/);
  await unsafe.close();
  const wrong = client.jsonldSession();
  await wrong.jsonldLines(["wrong-exit"]);
  await assert.rejects(wrong.close(), /exit status/);
});
