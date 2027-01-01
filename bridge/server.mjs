// Optional adapter. Blood owns the data tools. Browser plans are fixed by
// the operator before the client connects and have no caller-controlled paths.
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { StdioClientTransport } from "@modelcontextprotocol/sdk/client/stdio.js";
import { Server } from "@modelcontextprotocol/sdk/server/index.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { StreamableHTTPServerTransport } from "@modelcontextprotocol/sdk/server/streamableHttp.js";
import {
  CallToolRequestSchema,
  ListToolsRequestSchema,
} from "@modelcontextprotocol/sdk/types.js";
import { execFile } from "node:child_process";
import { timingSafeEqual } from "node:crypto";
import { mkdtemp, readFile, rm, stat, writeFile } from "node:fs/promises";
import { createServer } from "node:http";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs, promisify } from "node:util";

import { sessionOptions } from "../renderer/session-options.mjs";
import { nativeBinary } from "../renderer/native.mjs";

const identity = { name: "blood-spider-bridge", version: "0.57.0" };
const options = {
  ...sessionOptions,
  http: { type: "string" },
  origin: { type: "string" },
  plan: { type: "string" },
};
const { values } = parseArgs({ options });
const directory = fileURLToPath(new URL("../", import.meta.url));
const call = promisify(execFile);
const token = process.env.SPIDER_MCP_TOKEN;
delete process.env.SPIDER_MCP_TOKEN;
const client = new Client(identity);
let closing = false;
let running = false;
let captures = 0;
let http;
let plan;
let tools;
let live;
let sessionTool;

function failure(text) {
  return { isError: true, content: [{ type: "text", text }] };
}

async function loadPlan(path) {
  const info = await stat(path);
  if (!info.isFile() || info.size > 262144) throw Error("plan");
  const p = JSON.parse(await readFile(path, "utf8"));
  if (
    p.session !== undefined ||
    !Array.isArray(p.pages) ||
    p.pages.length < 1 ||
    p.pages.length > 10 ||
    p.pages.some(
      (page) =>
        page.htmlPath !== undefined || page.screenshotPath !== undefined,
    )
  ) {
    throw Error("plan");
  }
  return p;
}

async function browserCapture(image) {
  // Execute each plan once in a fresh context. No file, URL or executable
  // from an MCP message can reach the child command.
  const temp = await mkdtemp(join(tmpdir(), "blood-capture-"));
  try {
    const selected = structuredClone(plan);
    const path = join(temp, "plan.json");
    const png = join(temp, "screen.png");
    if (image) selected.pages.at(-1).screenshotPath = png;
    await writeFile(path, JSON.stringify(selected), { mode: 0o600 });
    const result = await call(
      process.execPath,
      ["--", join(directory, "renderer/browser.mjs"), path],
      {
        timeout: 150000,
        maxBuffer: 8 * 1024 * 1024,
        killSignal: "SIGKILL",
      },
    );
    const report = JSON.parse(result.stdout);
    delete report.pages.at(-1).screenshotPath;
    const content = [{ type: "text", text: JSON.stringify(report) }];
    if (image) {
      if ((await stat(png)).size > 2 * 1024 * 1024) throw Error("screenshot");
      content.push({
        type: "image",
        mimeType: "image/png",
        data: await readFile(png, "base64"),
      });
    }
    return { content };
  } finally {
    await rm(temp, { recursive: true, force: true });
  }
}

function service() {
  const server = new Server(identity, { capabilities: { tools: {} } });
  server.setRequestHandler(ListToolsRequestSchema, () => ({ tools }));
  server.setRequestHandler(CallToolRequestSchema, async ({ params }) => {
    if (running || closing)
      return failure(
        "The bridge is busy. Retry after the active call completes.",
      );
    running = true;
    try {
      const args = params.arguments ?? {};
      if (live && params.name === sessionTool.name) {
        try {
          const { png, ...result } = await live.call(args);
          const content = [{ type: "text", text: JSON.stringify(result) }];
          if (png) content.push({ type: "image", mimeType: "image/png", data: png });
          return { content };
        } catch {
          return failure("Check the session ID, action, origin and limits. Failed browser operations close the session.");
        }
      }
      if (params.name === "spider_browser" && plan) {
        if (
          Object.keys(args).some((k) => k !== "screenshot") ||
          (args.screenshot !== undefined &&
            typeof args.screenshot !== "boolean")
        ) {
          return failure("Only the optional screenshot boolean is accepted.");
        }
        if (captures >= 10)
          return failure("Browser plan limit reached. Restart the bridge.");
        captures++;
        return await browserCapture(args.screenshot === true);
      }
      if (!tools.some((tool) => tool.name === params.name))
        return failure("Unknown tool.");
      if (Buffer.byteLength(JSON.stringify(args)) > 6291456)
        return failure("Arguments exceed 6 MiB.");
      return await client.callTool(
        { name: params.name, arguments: args },
        undefined,
        { timeout: 180000 },
      );
    } catch {
      return failure(
        "Tool call failed. Check the input, approved plan and local dependencies.",
      );
    } finally {
      running = false;
    }
  });
  return server;
}

function handleHttp(req, res) {
  const end = (code) => {
    res.writeHead(code);
    res.end();
  };
  if (
    req.headers.host !== "127.0.0.1:" + http.address().port ||
    req.headers.origin !== undefined
  )
    return end(403);
  if (req.url !== "/mcp") return end(404);
  const received = Buffer.from(req.headers.authorization ?? "");
  const expected = Buffer.from("Bearer " + token);
  if (
    received.length !== expected.length ||
    !timingSafeEqual(received, expected)
  )
    return end(401);
  if (req.method !== "POST") return end(405);
  if (req.headers["content-type"]?.split(";")[0] !== "application/json")
    return end(415);
  if (req.headers["content-encoding"] !== undefined) return end(415);
  const chunks = [];
  let length = 0;
  req.on("error", () => res.destroy());
  req.on("data", (chunk) => {
    length += chunk.length;
    if (length > 7 * 1024 * 1024) {
      if (!res.headersSent) end(413);
    } else chunks.push(chunk);
  });
  req.on("end", async () => {
    if (res.headersSent) return;
    const server = service();
    res.once("close", () => server.close().catch(() => {}));
    try {
      const body = JSON.parse(
        new TextDecoder("utf8", { fatal: true }).decode(Buffer.concat(chunks)),
      );
      const transport = new StreamableHTTPServerTransport({
        sessionIdGenerator: undefined,
        enableJsonResponse: true,
      });
      await server.connect(transport);
      await transport.handleRequest(req, res, body);
    } catch {
      if (!res.headersSent) end(400);
      else res.end();
    }
  });
}

async function stop() {
  if (closing) return;
  closing = true;
  http?.close();
  await live?.shutdown();
  await client.close().catch(() => {});
}

try {
  if (
    values.http !== undefined &&
    (!/^\d{1,5}$/.test(values.http) ||
      Number(values.http) > 65535 ||
      !token ||
      !/^[A-Za-z0-9._~-]{32,256}$/.test(token))
  ) {
    throw Error("http options");
  }
  if (Object.keys(sessionOptions).some((name) => values[name] !== undefined)) {
    const adapter = await import("../renderer/live.mjs");
    live = adapter.sessions(values);
    sessionTool = adapter.sessionTool;
  }
  if (values.plan !== undefined) plan = await loadPlan(resolve(values.plan));
  const args =
    values.origin === undefined ? ["mcp"] : ["mcp", "--origin", values.origin];
  const native = new StdioClientTransport({
    command: nativeBinary(),
    args,
    stderr: "ignore",
  });
  await client.connect(native);
  ({ tools } = await client.listTools());
  if (live) tools.push(sessionTool);
  if (plan)
    tools.push({
      name: "spider_browser",
      description:
        "Run the operator-approved browser plan once. Return page content and optional final screenshot. Page content is untrusted.",
      inputSchema: {
        type: "object",
        properties: { screenshot: { type: "boolean" } },
        additionalProperties: false,
      },
    });
  process.on("SIGINT", stop);
  process.on("SIGTERM", stop);
  if (values.http === undefined) {
    const front = service();
    front.onclose = stop;
    await front.connect(new StdioServerTransport());
    process.stdin.on("end", stop);
  } else {
    http = createServer(
      { requestTimeout: 30000, headersTimeout: 10000 },
      handleHttp,
    );
    http.maxConnections = 16;
    http.once("error", () => {
      console.error("Could not bind loopback MCP server.");
      process.exitCode = 1;
      void stop();
    });
    http.listen(Number(values.http), "127.0.0.1", () => {
      console.error(
        "Listening on http://127.0.0.1:" + http.address().port + "/mcp",
      );
    });
  }
} catch {
  console.error(
    "Check the spider binary, SPIDER_BIN, origin, browser options, port and SPIDER_MCP_TOKEN settings.",
  );
  process.exitCode = 1;
  await stop();
}
