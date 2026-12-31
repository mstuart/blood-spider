import { strict as assert } from "node:assert";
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
