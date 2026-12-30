// Called by scripts/session.py with two local fixture origins and a private
// temporary directory. Exercise real SDK transports across separate calls.
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { randomBytes } from "node:crypto";
import { once } from "node:events";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { StdioClientTransport } from "@modelcontextprotocol/sdk/client/stdio.js";
import { StreamableHTTPClientTransport } from "@modelcontextprotocol/sdk/client/streamableHttp.js";

const [origin, other, directory] = process.argv.slice(2);
const script = fileURLToPath(new URL("./server.mjs", import.meta.url));
const args = [script, "--browser-origin", origin, "--block", "media,image", "--capture", "text"];
const identity = { name: "session-test", version: "0.2.0" };
const stdio = new Client(identity);
const http = new Client(identity);
const token = randomBytes(32).toString("hex");
let proc;

async function tool(client, input, denied = false) {
  const response = await client.callTool({ name: "spider_session", arguments: input });
  if (denied) {
    assert.equal(response.isError, true);
    assert.doesNotMatch(JSON.stringify(response), /sensitive|item=pen/);
    return;
  }
  assert(!response.isError, input.op);
  const result = JSON.parse(response.content[0].text);
  if (input.screenshot) {
    assert.equal(response.content[1].mimeType, "image/png");
    assert.equal(Buffer.from(response.content[1].data, "base64").subarray(1, 4).toString(), "PNG");
  }
  return result;
}

try {
  await stdio.connect(new StdioClientTransport({
    command: process.execPath,
    args: [...args, "--state-in", join(directory, "first.json"), "--state-out", join(directory, "second.json")],
    env: { ...process.env },
  }));
  const names = (await stdio.listTools()).tools.map((tool) => tool.name).sort();
  assert.deepEqual(names, ["spider_compare", "spider_extract", "spider_session"]);
  const open = { op: "open", url: origin + "/session" };
  await tool(stdio, { ...open, url: other + "/trap" }, true);
  await tool(stdio, { ...open, loadPath: "sensitive" }, true);
  const { session } = await tool(stdio, open);
  const call = (op, extra, denied) => tool(stdio, { session, op, ...extra }, denied);
  await tool(stdio, open, true);
  await tool(stdio, { op: "capture" }, true);
  await call("capture", { session: "wrong" }, true);
  await call("capture", { screenshotPath: "sensitive" }, true);
  await call("navigate", { url: other + "/trap" }, true);
  await call("navigate", { url: "file:///sensitive" }, true);
  await call("evaluate", { text: "sensitive" }, true);
  await call("click", { selector: "button >> text=sensitive" }, true);
  assert.match((await call("capture")).html, /<h1>shared<\/h1><p>blue<\/p>/);
  await call("navigate", { url: origin + "/form" });
  await call("fill", { selector: "#q", text: "Blue" });
  await call("click", { selector: "button" });
  await call("wait", { selector: ".done" });
  await call("scroll", { steps: 2 });
  await call("wait", { selector: ".scrolled", state: "attached" });
  const capture = await call("capture", { screenshot: true });
  assert.match(capture.html, /Blue ink ✓/);
  assert.equal(capture.scriptErrors, 0);
  assert(capture.blocked >= 7);
  assert(capture.network.some((entry) => entry.url === open.url));
  assert(capture.network.some((entry) => entry.type === "xhr" && entry.body === "✓"));
  assert(!JSON.stringify(capture.network).includes("item=pen"));
  assert.deepEqual(await call("close"), { closed: true, saved: true });
  await call("capture", {}, true);
  await tool(stdio, open, true);
  await stdio.close();

  proc = spawn(process.execPath, [...args, "--http", "0"], {
    env: { ...process.env, SPIDER_MCP_TOKEN: token }, stdio: ["ignore", "ignore", "pipe"],
  });
  const [line] = await once(proc.stderr, "data", { signal: AbortSignal.timeout(15000) });
  const endpoint = new URL(line.toString().trim().slice("Listening on ".length));
  await http.connect(new StreamableHTTPClientTransport(endpoint, {
    requestInit: { headers: { authorization: "Bearer " + token } },
  }));
  const first = await tool(http, { op: "open", url: origin + "/start" });
  assert.equal(first.url, origin + "/form");
  await tool(http, { op: "close", session: first.session });
  const fresh = await tool(http, open);
  assert.notEqual(first.session, fresh.session);
  await tool(http, { op: "capture", session: first.session }, true);
  const clean = await tool(http, { op: "capture", session: fresh.session });
  assert.match(clean.html, /<h1>new<\/h1><p>-<\/p>/);
  assert.equal(clean.network.length, 1);
  await tool(http, { op: "navigate", session: fresh.session, url: origin + "/private" }, true);
  await tool(http, { op: "capture", session: fresh.session }, true);
  await tool(http, { op: "open", url: origin + "/escape" }, true);
  console.log("Passed live browser SDK tests on stdio and authenticated loopback HTTP");
} finally {
  await stdio.close().catch(() => {});
  await http.close().catch(() => {});
  proc?.kill("SIGTERM");
}
