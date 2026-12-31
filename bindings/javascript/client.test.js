import { strict as assert } from "node:assert";
import { mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { Spider, SpiderError } from "./index.js";

const story =
  "<h1>News</h1><article><p>The ferry will leave West Pier at 21:30 on Fridays from July.</p></article>";
const links = "<a href='a'>α</a>\n<a href='a'>b</a><a>skip</a>";
const large = "<a href='x'>a</a>".repeat(1001);
const spider = new Spider();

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
  await assert.rejects(spider.css("x".repeat(1000000), "["), SpiderError);
  await assert.rejects(spider.css(large, "a"), /limit/);
  await assert.rejects(
    new Spider({ binary: "/missing/spider" }).markdown("x"),
    /ENOENT/,
  );
});

test("malformed child output is rejected", {
  skip: !process.env.SPIDER_BAD_BIN,
}, async () => {
  const bad = new Spider({ binary: process.env.SPIDER_BAD_BIN });
  await assert.rejects(bad.css("x", "a"), /Invalid css reply/);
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
