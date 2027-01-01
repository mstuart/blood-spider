import { strict as assert } from "node:assert";
import { getEventListeners, once } from "node:events";
import { mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { createServer } from "node:http";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { Writable } from "node:stream";
import { pipeline } from "node:stream/promises";
import { test } from "node:test";
import { setTimeout as delay } from "node:timers/promises";
import { Spider } from "./index.js";

const index = `<a class="product" href="/item#top">Item</a>
<a class="product" href="/item">Duplicate</a>
<a class="product" href="/blocked">Robots</a>
<a class="product" rel="nofollow" href="/private">Private</a>
<a href="/other">Unrelated</a>`;
const item = "<h1>Café</h1>\n";
const options = { follow: "a.product", depth: 1, limit: 25 };

// Gate the second response so the seed must arrive before the crawl finishes.
async function catalog(t, status = 200, listing = index) {
  const requests = [];
  let requested;
  const pending = new Promise(resolve => { requested = resolve; });
  const server = createServer((req, res) => {
    requests.push(req.url);
    const send = (html, code = 200) => {
      res.writeHead(code, {
        "Content-Type": "text/html; charset=utf-8",
        "Content-Length": Buffer.byteLength(html),
      });
      res.end(html);
    };
    if (req.url === "/robots.txt") send("User-agent: *\nDisallow: /blocked\n");
    else if (req.url === "/") send(listing);
    else if (req.url === "/first") send("First");
    else if (req.url === "/item") {
      requested(res);
      if (status !== 200) send(item, status);
    } else send("", 404);
  });
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  t.after(() => {
    server.close();
    server.closeAllConnections();
  });
  const url = `http://127.0.0.1:${server.address().port}/`;
  return { url, requests, pending, spider: new Spider({ timeoutMs: 8000 }) };
}

test("live crawl streams before completion and filters same-origin links", { timeout: 12000 }, async t => {
  const { url, requests, pending, spider } = await catalog(t);
  const pages = spider.crawlPages(url, options);
  t.after(() => pages.close());
  assert.deepEqual(await pages.next(), { done: false, value: { url, html: index, status: 200, depth: 0 } });
  const response = await pending;
  response.setHeader("Content-Length", Buffer.byteLength(item));
  response.setHeader("Content-Type", "text/html; charset=utf-8");
  response.end(item);
  const products = [];
  for await (const page of pages) products.push(page);
  assert.deepEqual(products, [{ url: url + "item", html: item, status: 200, depth: 1 }]);
  assert.deepEqual(requests, ["/robots.txt", "/", "/item"]);
  assert.equal((await pages.next()).done, true);
});

test("depth zero only requests the seed and robots denial rejects", async t => {
  const { url, requests, spider } = await catalog(t);
  const pages = spider.crawlPages(url, { depth: 0, limit: 1, requestTimeoutMs: 5000 });
  assert.equal((await pages.next()).value.html, index);
  assert.equal((await pages.next()).done, true);
  await assert.rejects(spider.crawlPages(url + "blocked").next(), /Robots/);
  assert.deepEqual(requests, ["/robots.txt", "/", "/robots.txt"]);
});

const fast = { jobs: 2, delayMs: 0, retries: 0, window: 16 };

for (const mode of ["rolling", "rollingPerWorker"]) {
  test(`${mode} yields the first child while the second is still pending`, { timeout: 12000 }, async t => {
    const { url, spider, pending } = await catalog(t, 200, '<a class="product" href="/first">First</a>' + index);
    const pages = spider.crawlPages(url, { ...options, ...fast, [mode]: true });
    t.after(() => pages.close());
    assert.equal((await pages.next()).value.url, url);
    assert.equal((await pages.next()).value.url, url + "first");
    const response = await pending;
    response.setHeader("Content-Type", "text/html");
    response.end("Second");
    assert.equal((await pages.next()).value.url, url + "item");
    assert.equal((await pages.next()).done, true);
  });
}

test("a late 503 rejects after a valid seed", async t => {
  const { url, spider } = await catalog(t, 503);
  const pages = spider.crawlPages(url, options);
  assert.equal((await pages.next()).value.url, url);
  await assert.rejects(pages.next(), /exited with 2.*503/);
});

test("break cancels a live request before its response", { timeout: 10000 }, async t => {
  const { url, spider, pending } = await catalog(t);
  const pages = spider.crawlPages(url, options);
  let disconnected;
  for await (const page of pages) {
    assert.equal(page.depth, 0);
    disconnected = once(await pending, "close");
    break;
  }
  assert.ok(disconnected);
  await disconnected;
  assert.equal((await pages.next()).done, true);
});

const url = "https://example.test/";
const seed = { url, html: "hello", status: 200, depth: 0 };
const good = JSON.stringify(seed);
const follow = 'a[data-name="a b"]';
const done = { done: true, value: undefined };

async function stub(t, body, {
  timeoutMs = 4000, crawl = { depth: 1, follow }, seedUrl = url, httpsPool, flags = [], method = "crawlPages",
} = {}) {
  const dir = await mkdtemp(join(tmpdir(), "crawl stub "));
  t.after(() => rm(dir, { recursive: true, force: true }));
  const binary = join(dir, "crawl.cjs");
  const args = ["crawl", seedUrl, "--stream", "--depth", String(crawl.depth ?? 2), "--limit", String(crawl.limit ?? 50)];
  if (crawl.follow) args.push("--follow", crawl.follow);
  args.push(...flags);
  await writeFile(binary, `#!/usr/bin/env node
const fs = require("node:fs");
fs.writeFileSync(__filename + ".pid", String(process.pid));
require("node:assert/strict").deepEqual(process.argv.slice(2), ${JSON.stringify(args)});
const seed = ${JSON.stringify({ ...seed, url: seedUrl })};
const good = JSON.stringify(seed);
const hang = () => setInterval(() => {}, 30000);
${body}\n`, { mode: 0o700 });
  const pages = new Spider({ binary, timeoutMs, httpsPool })[method](seedUrl, crawl);
  t.after(() => pages.close());
  return {
    pages, binary,
    async reaped() {
      const pid = Number(await readFile(binary + ".pid", "utf8"));
      assert.throws(() => process.kill(pid, 0), { code: "ESRCH" });
      await pages.close();
      assert.deepEqual(await pages.next(), done);
    },
  };
}

test("only explicit scheduling flags reach the CLI and only HTTPS uses the helper", async t => {
  const http = "http://example.test/";
  const httpsPool = "/trusted helper/spider-pool";
  const helper = ["--https-pool", httpsPool];
  const zero = ["--delay-ms", "0", "--retries", "0"];
  const fixed = ["--jobs", "2", ...zero, "--window", "16"];
  for (const [seedUrl, crawl, flags] of [
    [http, { rolling: false, rollingPerWorker: false }, []],
    [http, { requestTimeoutMs: 1 }, ["--timeout-ms", "1"]],
    [url, { requestTimeoutMs: 120000 }, [...helper, "--timeout-ms", "120000"]],
    [http, { jobs: 16, delayMs: 60000, retries: 5 }, ["--jobs", "16", "--delay-ms", "60000", "--retries", "5"]],
    [http, { jobs: 1, delayMs: 0, retries: 0, window: 1 }, ["--jobs", "1", ...zero, "--window", "1"]],
    [http, { ...fast, rolling: true }, [...fixed, "--rolling"]],
    [http, { ...fast, rollingPerWorker: true }, [...fixed, "--rolling-per-worker"]],
    [url, {}, helper],
    [url, fast, [...helper, ...fixed]],
    [url, { ...fast, rolling: true }, [...helper, ...fixed, "--rolling"]],
    [url, { delayMs: 0, retries: 0, window: 17, rolling: true }, [...helper, ...zero, "--window", "17", "--rolling"]],
    ["HTTPS://example.test/", { ...fast, window: 64 }, [...helper, "--jobs", "2", ...zero, "--window", "64"]],
  ]) {
    const { pages } = await stub(t, "console.log(good)", { seedUrl, crawl, httpsPool, flags });
    assert.equal((await pages.next()).value.url, seedUrl);
    assert.deepEqual(await pages.next(), done);
  }
});

test("invalid schedules and helper paths fail before spawn", () => {
  const binary = "/missing/spider";
  const http = "http://example.test/";
  const spider = new Spider({ binary, httpsPool: "./spider-pool" });
  for (const httpsPool of [null, true, 1, "", " ", "--jobs", " --renderer", url, "a\0b", "\ud800"]) {
    assert.throws(() => new Spider({ binary, httpsPool }), TypeError);
  }
  for (const key of ["jobs", "delayMs", "retries", "requestTimeoutMs", "window"]) {
    for (const value of [-1, false, 1.5, NaN, "1", Infinity, null]) {
      assert.throws(() => spider.crawlPages(http, { [key]: value }), RangeError);
    }
  }
  for (const bad of [
    { jobs: 0 }, { jobs: 17 }, { delayMs: 60001 }, { retries: 6 }, { window: 0 }, { window: 17 },
    { requestTimeoutMs: 0 }, { requestTimeoutMs: 120001 },
    { delayMs: 0, retries: 0, window: 1 }, { ...fast, jobs: 4, window: 3 },
  ]) assert.throws(() => spider.crawlPages(http, bad), RangeError);
  for (const bad of [
    { httpsPool: "./spider-pool" }, { timeoutMs: 5000 }, { delayMs: 0, window: 16 }, { retries: 0, window: 16 },
    { ...fast, retries: 1 }, { ...fast, delayMs: 1 }, { rolling: true }, { rollingPerWorker: true },
    { ...fast, rolling: true, rollingPerWorker: true }, { ...fast, rolling: "false" },
    { ...fast, rollingPerWorker: 1 }, { ...fast, rolling: null },
  ]) assert.throws(() => spider.crawlPages(http, bad), TypeError);
  assert.throws(() => new Spider({ binary }).crawlPages(url, fast), /httpsPool/);
  assert.throws(() => spider.crawlPages(url, { ...fast, window: 65 }), RangeError);
  assert.throws(() => spider.crawlPages(url, { ...fast, window: 1, rolling: true }), RangeError);
  assert.throws(() => spider.crawlPages(url, { ...fast, window: 17, rollingPerWorker: true }), TypeError);
});

test("reject invalid seeds and unsupported crawl options before starting Spider", async () => {
  const spider = new Spider({ binary: "/missing/spider" });
  for (const bad of [
    null, true, "", "--renderer", "file:///a", "https://", "https:bad", "http:///host",
    "http://127.1:8000/", "http://127.0.0.01/", "http://0x7f000001/", "http://2130706433/",
    "http://%31%32%37.%31/",
    "https://u:p@host/", "https://@host/", "http://host:/", "http://host:0/", "http://host:65536/",
    url + "\0", url + " ", url + "\\", url + "\ud800", url + "é".repeat(4096),
  ]) assert.throws(() => spider.crawlPages(bad), TypeError);
  for (const bad of [
    null, [], true, { renderer: "file" }, { cookies: "jar" }, { follow: null }, { follow: true },
    ...["", " ", " --renderer", "a\0", "\ud800", "é".repeat(257)].map(follow => ({ follow })),
  ]) assert.throws(() => spider.crawlPages(url, bad), TypeError);
  for (const n of [-1, false, 1.5, NaN, "1", Infinity, null]) {
    assert.throws(() => spider.crawlPages(url, { depth: n }), RangeError);
    assert.throws(() => spider.crawlPages(url, { limit: n }), RangeError);
  }
  assert.throws(() => spider.crawlPages(url, { depth: 33 }), RangeError);
  for (const limit of [0, 1001]) assert.throws(() => spider.crawlPages(url, { limit }), RangeError);
  await assert.rejects(spider.crawlPages(url).next(), /ENOENT/);
});

test("a delayed reader retains output after the worker exits, with default options", async t => {
  const { pages, reaped } = await stub(t, "console.log(good)", { timeoutMs: 400, crawl: {} });
  await delay(500);
  assert.deepEqual(await pages.next(), { done: false, value: seed });
  assert.deepEqual(await pages.next(), done);
  await reaped();
});

test("split UTF-8 and the exact HTML byte limit survive pipe boundaries", async t => {
  const { pages, reaped } = await stub(t, `
    const line = Buffer.from(JSON.stringify({...seed, html:"é".repeat(1048576)}) + "\\n");
    const cut = line.indexOf("é") + 1;
    process.stdout.write(line.subarray(0, cut), () => {
      setTimeout(() => process.stdout.end(line.subarray(cut)), 30);
    });
  `, { crawl: { depth: 32, limit: 1000, follow: "é".repeat(256) } });
  const { value } = await pages.next();
  assert.equal(value.html, "é".repeat(1048576));
  assert.deepEqual(await pages.next(), done);
  await reaped();
});

test("empty, malformed, duplicate, or inconsistent seed replies stop the process", async t => {
  const invalid = [
    "", "\n", "broken\n", "[]\n", "{}\n", good.replace("{", '{"d\\u0065pth":0,') + "\n",
    good.replace('"depth":0', '"depth":0.0') + "\n",
    good.replace('"status":200', '"status":200.000000000000001') + "\n",
    ...[
      { html: null }, { html: "\ud800" }, { status: true }, { status: 206 }, { status: 301 },
      { depth: false }, { depth: 1 }, { extra: true }, { url: url + "#fragment" },
      { url: "https://other.test/" }, { url: "http://example.test/" }, { url: "https://example.test:8080/" },
    ].map(fields => JSON.stringify({ ...seed, ...fields }) + "\n"),
  ];
  for (const frame of invalid) {
    const { pages, reaped } = await stub(t, `process.stdout.write(${JSON.stringify(frame)})`);
    await assert.rejects(pages.next(), { name: "SpiderError", message: /no seed|Invalid crawl page 1/ });
    await reaped();
  }
  const { pages } = await stub(t, "process.stdout.write(Buffer.from([255, 10]))");
  await assert.rejects(pages.next(), /Invalid crawl page 1/);
});

test("preserve valid records before terminal errors or malformed tails", async t => {
  for (const [tail, message] of [
    ["process.exitCode = 1", /exited with 1/],
    ["console.error('failure'); process.exitCode = 2", /exited with 2.*failure/],
    ["process.stdout.write(good)", /Unterminated/],
    ["console.log('broken'); hang()", /Invalid crawl page 2/],
    ["console.log(JSON.stringify({...seed, depth:1}))", /Invalid crawl page 2/],
    ["console.log(JSON.stringify({...seed, url:seed.url+'b'}))", /Invalid crawl page 2/],
    ["console.log(JSON.stringify({...seed, depth:2, url:seed.url+'b'}))", /Invalid crawl page 2/],
  ]) {
    const { pages, reaped } = await stub(t, "console.log(good); " + tail);
    assert.deepEqual((await pages.next()).value, seed);
    await assert.rejects(pages.next(), message);
    await reaped();
  }
});

test("enforce attempt, depth, HTML, frame and diagnostic budgets", async t => {
  for (const [body, message, crawl] of [
    ["console.log(good); console.log(JSON.stringify({...seed, depth:1, url:seed.url+'b'}))", /page 2/, { limit: 1 }],
    ["console.log(good); console.log(JSON.stringify({...seed, depth:1, url:seed.url+'b'}))", /page 2/, { depth: 0 }],
    [`[0,1,2,1].forEach((depth, i) => console.log(JSON.stringify({...seed, depth, url:seed.url+i})))`, /page 4/, {}],
    ["console.log(JSON.stringify({...seed, html:'é'.repeat(1048577)}))", /page 1/],
    ["process.stdout.write('x'.repeat(13 * 1024 ** 2)); hang()", /size limit/],
    ["process.stderr.write('x'.repeat(1024 ** 2 + 1)); hang()", /stderr/],
  ]) {
    const { pages, reaped } = await stub(t, body, { crawl });
    await assert.rejects(async () => { for await (const page of pages) assert.ok(page.url); }, message);
    await reaped();
  }
});

test("deadline includes incomplete lines and the wait for exit", async t => {
  for (const body of ["process.stdout.write('x')", "process.stdout.end()"]) {
    const { pages, reaped, binary } = await stub(t, body + '; fs.writeFileSync(__filename + ".ready", "yes"); hang()', { timeoutMs: 400 });
    // Start the read deadline after the worker has written the fragment
    // or closed stdout. A slow Node startup would test a different timeout.
    const expires = Date.now() + 10000;
    for (;;) {
      try {
        await readFile(binary + ".ready");
        break;
      } catch (error) {
        if (error.code !== "ENOENT" || Date.now() >= expires) throw error;
        await delay(10);
      }
    }
    await assert.rejects(pages.next(), /timed out/);
    await reaped();
  }
});

test("consumer exceptions and close during a pending read reap the worker", async t => {
  const one = await stub(t, "console.log(good); hang()");
  const consumer = new Error("consumer");
  await assert.rejects(async () => {
    for await (const page of one.pages) throw consumer;
  }, consumer);
  await one.reaped();

  const { pages, reaped } = await stub(t, "console.log(good); hang()");
  assert.deepEqual((await pages.next()).value, seed);
  const next = pages.next();
  await assert.rejects(pages.next(), { name: "SpiderError", message: /busy/ });
  await Promise.all([pages.close(), pages.close()]);
  assert.deepEqual(await next, done);
  await reaped();
});

test("crawl signals are checked before spawn and detached on completion or error", async t => {
  const spider = new Spider({ binary: "/missing/spider" });
  for (const signal of [null, true, { aborted: false }, new AbortController()]) {
    assert.throws(() => spider.crawlPages(url, { signal }), TypeError);
  }
  const cancelled = spider.crawlPages(url, { signal: AbortSignal.abort() });
  assert.deepEqual(await cancelled.next(), done);
  await cancelled.close();

  const { signal } = new AbortController();
  await assert.rejects(spider.crawlPages(url, { signal }).next(), /ENOENT/);
  assert.equal(getEventListeners(signal, "abort").length, 0);
  const open = await stub(t, "console.log(good); hang()", { crawl: { signal } });
  assert.deepEqual((await open.pages.next()).value, seed);
  await open.pages.close();
  assert.equal(getEventListeners(signal, "abort").length, 0);
  await open.reaped();
  for (const code of [0, 2]) {
    const { pages, reaped } = await stub(t, `console.log(good); process.exitCode = ${code}`, { crawl: { signal } });
    assert.deepEqual((await pages.next()).value, seed);
    if (code) await assert.rejects(pages.next(), /exited with 2/);
    else assert.deepEqual(await pages.next(), done);
    assert.equal(getEventListeners(signal, "abort").length, 0);
    await reaped();
  }
});

test("idle readers exert backpressure across more than 64 MiB of output", async t => {
  const { pages, reaped, binary } = await stub(t, `
    console.log(good);
    (async () => {
      const html = 'x'.repeat(1024 ** 2);
      for (let i = 0; i < 65; i++) {
        const line = JSON.stringify({...seed, url:seed.url+i, depth:1, html}) + "\\n";
        await new Promise(resolve => process.stdout.write(line, resolve));
        if (!i) fs.writeFileSync(__filename + ".drained", "yes");
      }
    })();
  `, { timeoutMs: 1000, crawl: { limit: 100 } });
  assert.equal((await pages.next()).value.depth, 0);
  await delay(1100);
  await assert.rejects(readFile(binary + ".drained"), { code: "ENOENT" });
  let bytes = 0;
  for await (const page of pages) bytes += page.html.length;
  assert.equal(bytes, 65 * 1024 ** 2);
  assert.equal(await readFile(binary + ".drained", "utf8"), "yes");
  await reaped();
});

const article = {
  title: "Route", author: "", published: "", canonical: "https://publisher.example/story",
  text: "The ferry will leave West Pier at 21:30 on Fridays from July.\n\nBoats sail daily from March to November.",
  blocks: 2,
};
const collection = { text: article.text, blocks: 2, region: "main" };
const story = `<title>Route</title><link rel="canonical" href="${article.canonical}">
<main><div class="filter-options">Sizes</div><article><p>${article.text.replace("\n\n", "</p><p>")}</p></article></main>`;

test("aborting a pipeline interrupts a pending collection read and preserves the pipeline error", async t => {
  const controller = new AbortController();
  const { signal } = controller;
  const record = { source: url, collection };
  const line = JSON.stringify(record);
  const { pages, reaped } = await stub(t, `console.log(${JSON.stringify(line)}); hang()`, {
    method: "crawlCollections", flags: ["--collections"], crawl: { signal },
  });
  const seen = [];
  const sink = new Writable({
    objectMode: true,
    write(value, encoding, callback) {
      seen.push(value);
      callback();
      // Let pipeline pull the next record before we abort.
      setImmediate(() => controller.abort());
    },
  });
  await assert.rejects(pipeline(pages, sink, { signal }), { name: "AbortError", code: "ABORT_ERR" });
  assert.deepEqual(seen, [record]);
  await reaped();
});

test("an abort between article reads discards buffered records", async t => {
  const controller = new AbortController();
  const record = { source: url, article };
  const lines = [record, { ...record, source: url + "child" }].map(item => JSON.stringify(item)).join("\n");
  const { pages, reaped } = await stub(t, `console.log(${JSON.stringify(lines)}); hang()`, {
    method: "crawlArticles", flags: ["--articles"], crawl: { signal: controller.signal },
  });
  assert.deepEqual((await pages.next()).value, record);
  controller.abort();
  assert.deepEqual(await pages.next(), done);
  await reaped();
});

test("a failing pipeline sink cancels an in-flight article request", { timeout: 12000 }, async t => {
  const { spider, url, pending } = await catalog(t, 200, story + index);
  spider.timeoutMs = 30000; // A crawl timeout must not be what disconnects the request.
  const failure = new Error("sink failed");
  let disconnected;
  const sink = new Writable({
    objectMode: true,
    write(value, encoding, callback) {
      pending.then(response => {
        disconnected = once(response, "close");
        callback(failure);
      });
    },
  });
  await assert.rejects(pipeline(({ signal }) => {
    const articles = spider.crawlArticles(url, { ...options, delayMs: 0, signal });
    t.after(() => articles.close());
    return articles;
  }, sink), error => error === failure);
  assert.ok(disconnected);
  await disconnected;
});

for (const [method, reader, payload] of [
  ["crawlArticles", "article", article],
  ["crawlCollections", "collection", collection],
]) {
  const flag = `--${reader}s`;
  const record = { source: url + "child", [reader]: payload };
  const line = JSON.stringify(record);
  const config = { method, flags: [flag] };

  test(`${method} skips a navigation seed and reads a child in a rolling crawl`, { timeout: 12000 }, async t => {
    const { url, spider, requests, pending } = await catalog(t, 200, `<nav>${index}</nav>`);
    const stream = spider[method](url, {
      ...options, ...fast, rolling: true, ...(reader === "collection" && { filterControls: true }),
    });
    t.after(() => stream.close());
    const response = await pending;
    response.writeHead(200, { "Content-Type": "text/html", "Content-Length": Buffer.byteLength(story) });
    response.end(story);
    assert.deepEqual(await stream.next(), { done: false, value: { source: url + "item", [reader]: payload } });
    assert.deepEqual(await stream.next(), done);
    assert.deepEqual(requests, ["/robots.txt", "/", "/item"]);
  });

  test(`${method} rejects a real crawl with no content`, async t => {
    const { url, spider } = await catalog(t, 200, "<nav>Home</nav>");
    const stream = spider[method](url, { depth: 0 });
    await assert.rejects(stream.next(), { name: "SpiderError", message: /exited with 1/ });
    assert.deepEqual(await stream.next(), done);
  });

  test(`${method} cancels a pending network request on break`, { timeout: 12000 }, async t => {
    const { url, spider, pending } = await catalog(t, 200, story + index);
    const stream = spider[method](url, { ...options, delayMs: 0 });
    t.after(() => stream.close());
    let disconnected;
    for await (const result of stream) {
      assert.equal(result.source, url);
      assert.ok(result[reader].text);
      if (reader === "collection") assert.ok(result.collection.text.startsWith("Sizes\n\n"));
      disconnected = once(await pending, "close");
      break;
    }
    assert.ok(disconnected);
    await disconnected;
    assert.deepEqual(await stream.next(), done);
  });

  test(`${method} forwards the HTTPS schedule and checks terminal status after a record`, async t => {
    const httpsPool = "/trusted helper/spider-pool";
    const crawl = { ...fast, requestTimeoutMs: 5000, window: 64, rolling: true,
      ...(reader === "collection" && { filterControls: true }) };
    const flags = ["--https-pool", httpsPool, "--jobs", "2", "--delay-ms", "0", "--retries", "0",
      "--timeout-ms", "5000", "--window", "64", "--rolling", flag];
    if (reader === "collection") flags.push("--filter-controls");
    const { pages, reaped } = await stub(t, `console.log(${JSON.stringify(line)}); process.exitCode = 1`,
      { method, crawl, flags, httpsPool });
    assert.deepEqual((await pages.next()).value, record);
    await assert.rejects(pages.next(), /exited with 1/);
    await reaped();
  });

  test(`${method} closes an outstanding read after multiple results`, async t => {
    const second = { ...record, source: url + "another" };
    const { pages, reaped } = await stub(t, `
      console.log(${JSON.stringify(line)});
      console.log(JSON.stringify(${JSON.stringify(second)}));
      hang();
    `, config);
    assert.deepEqual((await pages.next()).value, record);
    assert.deepEqual((await pages.next()).value, second);
    const pending = pages.next();
    await pages.close();
    assert.deepEqual(await pending, done);
    await reaped();
  });

  test(`${method} rejects malformed records and invalid sources even without a seed`, async t => {
    const badValues = [
      null, { ...payload, blocks: 1 }, { ...payload, blocks: 0, text: "" },
      { ...payload, extra: true }, { ...payload, text: "A\n\n\ud800" },
      reader === "article" ? { ...payload, author: null } : { ...payload, region: "sidebar" },
    ];
    const invalid = [
      good, line.replace("{", '{"s\\u006furce":"https://wrong.test/",'),
      line.replace('"blocks":2', '"blocks":2.0'), line.replace('"blocks":2', '"blocks":0,"blocks":2'),
      JSON.stringify({ ...record, status: 200 }),
      ...[null, "https://other.test/", "http://example.test/", "https://example.test:8080/",
        url + "#hash", "https://user@example.test/"]
        .map(source => JSON.stringify({ ...record, source })),
      ...badValues.map(value => JSON.stringify({ ...record, [reader]: value })),
    ];
    for (const frame of invalid) {
      const { pages, reaped } = await stub(t, `console.log(${JSON.stringify(frame)}); hang()`, config);
      await assert.rejects(pages.next(), { name: "SpiderError", message: /Invalid crawl page 1/ });
      await reaped();
    }
  });

  test(`${method} stops on duplicate sources, limits or a missing result`, async t => {
    for (const [crawl, second] of [
      [{}, record], [{ limit: 1 }, { ...record, source: url }], [{ depth: 0 }, { ...record, source: url }],
    ]) {
      const body = `console.log(${JSON.stringify(line)}); console.log(JSON.stringify(${JSON.stringify(second)}));`;
      const { pages, reaped } = await stub(t, body, { ...config, crawl });
      assert.deepEqual((await pages.next()).value, record);
      await assert.rejects(pages.next(), /Invalid crawl page 2/);
      await reaped();
    }
    const { pages, reaped } = await stub(t, "", config);
    await assert.rejects(pages.next(), /returned no/);
    await reaped();
  });
}

test("reader options are validated before spawning the CLI", () => {
  const spider = new Spider({ binary: "/missing/spider" });
  assert.throws(() => spider.crawlPages(url, { filterControls: true }), TypeError);
  assert.throws(() => spider.crawlArticles(url, { filterControls: false }), TypeError);
  assert.throws(() => spider.crawlCollections(url, { filterControls: "false" }), TypeError);
  for (const method of ["crawlArticles", "crawlCollections"]) {
    assert.throws(() => spider[method](url, { largeFile: true }), TypeError);
    assert.throws(() => spider[method](url, { depth: -1 }), RangeError);
    assert.throws(() => spider[method](url, { rolling: true }), TypeError);
    assert.throws(() => spider[method]("https://user@example.test/"), TypeError);
  }
});
