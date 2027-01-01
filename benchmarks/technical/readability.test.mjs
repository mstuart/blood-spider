import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

const driver = fileURLToPath(new URL("./readability.mjs", import.meta.url));
const limit = 4 * 1024 ** 2;

function run(input, ...args) {
  const result = spawnSync(process.execPath, [driver, ...args], {
    input, encoding: "utf8", timeout: 30000, maxBuffer: limit * 2,
  });
  assert.ifError(result.error);
  assert.equal(result.signal, null);
  return result;
}

function output(input) {
  const { status, stdout, stderr } = run(input);
  assert.equal(status, 0, stderr);
  assert.equal(stderr, "");
  return stdout;
}

test("only the article body is emitted, with inline runs and code whitespace intact", () => {
  const code = "fn main() {\n  send(&quot;hi&quot;)\n}";
  const html = "<title>Manual</title><h1>Manual</h1><article>" +
    "<p>We<em>st</em> hall.</p><p>First<strong>line</strong><br>Second line.</p>" +
    "<pre>" + code + "</pre><p>Last.</p></article>";
  assert.equal(output(html), 'West hall.\nFirstline\nSecond line.\nfn main() {\n  send("hi")\n}\nLast.');
});

test("input stays UTF-8 and only static text contributes to the result", () => {
  const html = '<meta charset="windows-1252"><link rel="stylesheet" href="/theme.css">' +
    '<article><p>Café 東 &amp; <a href="/topics">topics</a>.</p></article>' +
    '<script>document.body.textContent = "Unexpected"</script><script src="/app.js"></script>' +
    '<iframe src="/frame"></iframe><img src="/thumb.png">';
  assert.equal(output(html), "Café 東 & topics.");
});

test("no article is a successful empty result", () => {
  assert.equal(output("<title>Empty document</title>"), "");
});

test("a 4 MiB page can return a body larger than the default subprocess buffer", () => {
  const body = "漢".repeat((limit - 7) / 3);
  const page = "<p>" + body + "</p>";
  assert.equal(Buffer.byteLength(page), limit);
  assert.ok(output(page) === body, "4 MiB body did not round-trip");
});

test("invalid input and extra arguments fail without returning partial text", () => {
  for (const result of [
    run(Buffer.from([0x61, 0xC3])),
    run("é".repeat(limit / 2) + "x"),
    run("<p>Private.</p>", "unused"),
  ]) {
    assert.equal(result.status, 1);
    assert.equal(result.stdout, "");
    assert.match(result.stderr, /^(Expected one UTF-8 HTML document up to 4 MiB on stdin|Usage: node readability.mjs < page.html)\n$/);
  }
});
