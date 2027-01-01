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
const identity = { name: "session-test", version: "0.56.0" };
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
  const { tools } = await stdio.listTools();
  const names = tools.map((tool) => tool.name).sort();
  const schema = tools.find((tool) => tool.name === "spider_session").inputSchema;
  for (const op of ["status", "hover", "check", "select", "press", "extract", "collect", "reload"]) {
    assert(schema.properties.op.enum.includes(op));
  }
  assert.equal(schema.properties.fields.maxProperties, 16);
  assert.equal(schema.properties.fields.additionalProperties.properties.matchKeyAttr.type, "string");
  assert.equal(schema.properties.keyAttr.type, "string");
  assert.equal(schema.properties.pageMarker.type, "string");
  assert.equal(schema.properties.pageAttr.pattern, schema.properties.attr.pattern);
  assert.equal(schema.properties.values.maxItems, 16);
  assert.equal(schema.properties.values.uniqueItems, true);
  assert.deepEqual(names, ["spider_compare", "spider_extract", "spider_read", "spider_session"]);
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
  await call("press", { selector: "input", key: "Control+L" }, true);
  await call("extract", { selector: "p", limit: 101 }, true);
  await call("wait", { selector: "p", text: "sensitive", timeoutMs: 30001 }, true);
  await call("wait", { selector: "p", value: "sensitive" }, true);
  await call("select", { selector: "select", value: ["sensitive"] }, true);
  await call("check", { selector: "input", checked: "false" }, true);
  await call("reload", { url: other }, true);
  await call("close", { save: "sensitive" }, true);
  const status = await call("status");
  assert.equal(status.remaining, 62);
  assert(status.expiresInMs > 0 && status.expiresInMs <= 300000);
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
  await call("navigate", { url: origin + "/dynamic" });
  await call("hover", { selector: "#menu" });
  await call("select", { selector: "select", value: "blue" });
  await call("check", { selector: "#stock", checked: true });
  await call("wait", { selector: "#apply", state: "enabled" });
  await call("press", { selector: "#apply", key: "Enter" });
  await call("wait", { selector: "h1", attr: "data-status", value: "ready", timeoutMs: 3000 });
  await call("wait", { selector: "h1", text: "Showing blue" });
  const scoped = await call("extract", { selector: "li", attr: "data-id", limit: 1 });
  assert.deepEqual(scoped.values, ["1"]);
  assert(scoped.truncated && !("html" in scoped) && !("network" in scoped));
  await call("navigate", { url: origin + "/filters" });
  await call("select", { selector: "#topics", values: ["sensitive", "sensitive"] }, true);
  await call("select", { selector: "#topics", values: ["black", "blue"] });
  const selected = { selector: "#topics option:checked", attr: "value" };
  assert.deepEqual((await call("extract", selected)).values, ["blue", "black"]);
  await call("select", { selector: "#topics", values: [] });
  assert.deepEqual((await call("extract", selected)).values, []);
  await call("navigate", { url: origin + "/pager" });
  const pager = { selector: "p", loadMore: "button", pageAttr: "data-page", maxRounds: 2 };
  await call("collect", pager, true);
  await call("collect", { ...pager, pageMarker: "button >> sensitive" }, true);
  const pages = await call("collect", { ...pager, pageMarker: "button" });
  assert.deepEqual(pages.values, ["Ink", "Pen"]);
  assert.equal(pages.url, origin + "/pager?page=3");
  assert.equal(pages.rounds, 2);
  assert.equal(pages.stopReason, "max-rounds");
  await call("navigate", { url: origin + "/browser-rows.html" });
  const rows = { selector: "li", keyAttr: "data-id", scroll: true, timeoutMs: 1200 };
  await call("collect", { ...rows, fields: { price: { evaluate: "sensitive" } } }, true);
  const price = { selector: ".price", matchKeyAttr: "data-item" };
  await call("collect", { ...rows, fields: { price } }, true);
  const products = await call("collect", { ...rows, fields: { price: { ...price, required: true } } });
  assert.deepEqual(products.rows.map(({ key }) => key), ["101", "102", "103", "104"]);
  assert.deepEqual(products.rows.map(({ conflicted }) => conflicted), [false, false, true, false]);
  assert.deepEqual(products.conflicts, [{ key: "103", fields: { price: "$12" } }]);
  assert.equal(products.stopReason, "no-new-keys");
  assert.equal(products.rounds, 3);
  await call("navigate", { url: origin + "/tab" });
  await call("reload");
  assert.deepEqual((await call("extract", { selector: "p" })).values, ["blue2"]);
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
  const next = await tool(http, open);
  await tool(http, { op: "wait", session: next.session, selector: "p", text: "sensitive", timeoutMs: 120 }, true);
  await tool(http, { op: "status", session: next.session }, true);
  const final = await tool(http, open);
  assert.notEqual(final.session, next.session);
  await tool(http, { op: "close", session: final.session });
  console.log("Passed live browser SDK tests on stdio and authenticated loopback HTTP");
} finally {
  await stdio.close().catch(() => {});
  await http.close().catch(() => {});
  proc?.kill("SIGTERM");
}
