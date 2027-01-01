// Test strict HTTP transport rules and execute a fixed Chromium plan on loopback.
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { randomBytes } from "node:crypto";
import { once } from "node:events";
import { mkdtemp, rm, writeFile } from "node:fs/promises";
import { createServer } from "node:http";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { StdioClientTransport } from "@modelcontextprotocol/sdk/client/stdio.js";
import { StreamableHTTPClientTransport } from "@modelcontextprotocol/sdk/client/streamableHttp.js";

const token = randomBytes(32).toString("hex");
const identity = { name: "spider-test", version: "0.59.0" };
const scratch = await mkdtemp(join(tmpdir(), "spider-bridge-test-"));
const script = fileURLToPath(new URL("./server.mjs", import.meta.url));
const plan = join(scratch, "plan.json");
const site = createServer((req, res) => {
  if (req.url === "/robots.txt") {
    res.end("User-agent: *\nDisallow: /no");
    return;
  }
  res.setHeader("Content-Type", "text/html");
  res.end(
    "<button onclick='this.textContent=\"Changed\"'>Go</button><h1>Blue</h1>",
  );
});
let proc;
const stdio = new Client(identity);
const client = new Client(identity);
try {
  await stdio.connect(
    new StdioClientTransport({
      command: process.execPath,
      args: [script],
      env: process.env.SPIDER_BIN === undefined ? {} : { SPIDER_BIN: process.env.SPIDER_BIN },
    }),
  );
  assert.deepEqual((await stdio.listTools()).tools.map((t) => t.name).sort(), [
    "spider_compare",
    "spider_extract",
    "spider_read",
  ]);
  const result = await stdio.callTool({
    name: "spider_extract",
    arguments: {
      html: "<p>Hi</p>",
      schema: { fields: [{ name: "title", css: "p" }] },
    },
  });
  assert.equal(JSON.parse(result.content[0].text)[0].data.title, "Hi");
  const read = await stdio.callTool({
    name: "spider_read",
    arguments: { html: "<nav>Menu</nav><main><h1>Hello</h1></main>", mode: "main_markdown" },
  });
  assert.deepEqual(JSON.parse(read.content[0].text), { ok: true, markdown: "# Hello\n" });
  await stdio.close();

  site.listen(0, "127.0.0.1");
  await once(site, "listening");
  const origin = "http://127.0.0.1:" + site.address().port;
  await writeFile(
    plan,
    JSON.stringify({
      pages: [{ url: origin, validate: { css: "button", contains: "Changed" }, actions: [
        { click: "button" }, { wait: "button", text: "Changed" }, { extract: "button" },
      ] }],
    }),
  );
  proc = spawn(
    process.execPath,
    [script, "--http", "0", "--origin", origin, "--plan", plan],
    {
      env: { ...process.env, SPIDER_MCP_TOKEN: token },
      stdio: ["ignore", "ignore", "pipe"],
    },
  );
  const [line] = await once(proc.stderr, "data", {
    signal: AbortSignal.timeout(15000),
  });
  const ready = line.toString().trim();
  assert.match(ready, /^Listening on http:\/\/127\.0\.0\.1:\d+\/mcp$/);
  const url = new URL(ready.slice("Listening on ".length));
  const headers = { authorization: "Bearer " + token };
  assert.equal((await fetch(url)).status, 401);
  assert.equal(
    (
      await fetch(url, {
        headers: {
          authorization:
            "Bearer " + token.replace(/.$/, (c) => (c === "0" ? "1" : "0")),
        },
      })
    ).status,
    401,
  );
  assert.equal((await fetch(url, { headers })).status, 405);
  assert.equal(
    (
      await fetch(url, {
        headers: { ...headers, origin: "https://untrusted.invalid" },
      })
    ).status,
    403,
  );
  await client.connect(
    new StreamableHTTPClientTransport(url, { requestInit: { headers } }),
  );
  const names = (await client.listTools()).tools.map((tool) => tool.name);
  assert.equal(names.length, 6);
  assert.ok(names.includes("spider_read"));
  const fetched = await client.callTool({
    name: "spider_fetch",
    arguments: { url: origin + "/", css: "h1" },
  });
  assert.match(fetched.content[0].text, /Blue/);
  const invalid = await client.callTool({
    name: "spider_browser",
    arguments: { url: origin + "/override" },
  });
  assert.equal(invalid.isError, true);
  const capture = await client.callTool({
    name: "spider_browser",
    arguments: { screenshot: true },
  });
  assert.match(capture.content[0].text, />Changed<\/button>/);
  assert.deepEqual(JSON.parse(capture.content[0].text).pages[0].validation.values, ["Changed"]);
  assert.deepEqual(JSON.parse(capture.content[0].text).pages[0].extractions, [
    { url: origin + "/", values: ["Changed"], truncated: false },
  ]);
  assert.equal(capture.content[1].mimeType, "image/png");
  assert.equal(
    Buffer.from(capture.content[1].data, "base64").subarray(1, 4).toString(),
    "PNG",
  );
  console.log(
    "Passed SDK stdio, authenticated HTTP, pinned capture and screenshot checks",
  );
} finally {
  await client.close().catch(() => {});
  await stdio.close().catch(() => {});
  proc?.kill("SIGTERM");
  site.close();
  await rm(scratch, { recursive: true, force: true });
}
