// Exercise both native child launches from outside the source tree.
import assert from "node:assert/strict";
import { execFile } from "node:child_process";
import { once } from "node:events";
import { copyFile, mkdtemp, rm, writeFile } from "node:fs/promises";
import { createServer } from "node:http";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { promisify } from "node:util";
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { StdioClientTransport } from "@modelcontextprotocol/sdk/client/stdio.js";
import { nativeBinary } from "../renderer/native.mjs";

const cwd = await mkdtemp(join(tmpdir(), "spider install "));
const cli = process.platform === "win32" ? "installed CLI.exe" : "installed CLI";
const binary = join(cwd, cli);
const bridge = fileURLToPath(new URL("./server.mjs", import.meta.url));
const adapter = fileURLToPath(new URL("../renderer/browser.mjs", import.meta.url));
const client = new Client({ name: "installed-test", version: "1" });
const hits = [];
const site = createServer((req, res) => {
  hits.push(req.url);
  if (req.url === "/robots.txt") return res.writeHead(404).end();
  res.writeHead(200, { "Content-Type": "text/html" }).end("<h1>Notebook</h1>");
});
try {
  await copyFile(nativeBinary(), binary);
  site.listen(0, "127.0.0.1");
  await once(site, "listening");
  const url = "http://127.0.0.1:" + site.address().port + "/";
  const plan = { strategy: "http", pages: [{ url, validate: { css: "h1" }, includeHtml: false }] };
  await writeFile(join(cwd, "plan.json"), JSON.stringify(plan));
  // A relative path happens to exist here. Reject it and missing paths
  // before any site request, even if the checkout has a native build.
  for (const value of [cli, join(cwd, "private-missing"), cwd]) {
    for (const args of [[adapter, "plan.json"], [bridge]]) {
      await assert.rejects(promisify(execFile)(process.execPath, args, {
        cwd, timeout: 10000, env: { ...process.env, SPIDER_BIN: value },
      }), (error) => error.code === 1 && error.stderr.includes("SPIDER_BIN") &&
        !error.stderr.includes("private-missing"));
    }
  }
  assert.deepEqual(hits, []);
  await client.connect(new StdioClientTransport({
    command: process.execPath,
    args: [bridge, "--plan", "plan.json"],
    cwd, env: { SPIDER_BIN: binary },
  }));
  const result = await client.callTool({ name: "spider_browser", arguments: {} });
  assert.ok(!result.isError, result.content[0].text);
  const report = JSON.parse(result.content[0].text);
  assert.deepEqual(report.pages[0].validation.values, ["Notebook"]);
  assert.equal(report.metrics.launches, 0);
  assert.deepEqual(hits, ["/robots.txt", "/"]);
  console.log("Installed CLI, MCP bridge and browser validation passed");
} finally {
  await client.close();
  site.close();
  site.closeAllConnections();
  await rm(cwd, { recursive: true, force: true });
}
