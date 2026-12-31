import assert from "node:assert/strict";
import { execFile, execFileSync } from "node:child_process";
import { once } from "node:events";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { createServer } from "node:http";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../../", import.meta.url));
const rounds = Number(process.argv[2] ?? 3);
assert(Number.isInteger(rounds) && rounds >= 1 && rounds <= 20, "rounds must be 1 to 20");
const env = {
  ...process.env,
  CRAWLEE_DISABLE_BROWSER_SANDBOX: "false", CRAWLEE_PERSIST_STORAGE: "false", CRAWLEE_LOG_LEVEL: "ERROR",
  CHROMIUM_PATH: process.env.CHROMIUM_PATH || "/usr/bin/chromium",
  NO_PROXY: "*", no_proxy: "*",
};
const stats = {
  node: process.version,
  chromium: execFileSync(env.CHROMIUM_PATH, ["--version"], { encoding: "utf8" }).trim(),
  dependencies: JSON.parse(readFileSync(new URL("package.json", import.meta.url))).dependencies,
  rounds,
  trials: [],
};
let documents = 0;
const server = createServer((req, res) => {
  if (req.url === "/robots.txt") return res.writeHead(200, { "content-type": "text/plain" }).end("User-agent: *\nAllow: /");
  const match = /^\/(dynamic|static)\/(\d+)$/.exec(req.url);
  if (!match) return res.writeHead(404).end();
  documents++;
  const text = "Notebook " + match[2];
  const html = match[1] === "static" ? '<h1 class="ready">' + text + "</h1>" :
    '<h1>Loading</h1><script>setTimeout(()=>{const h=document.querySelector("h1");h.textContent=' +
    JSON.stringify(text) + ';h.className="ready"},50)</script>';
  res.writeHead(200, { "content-type": "text/html; charset=utf-8", "cache-control": "no-store" })
    .end('<!doctype html><link rel="icon" href="data:,">' + html);
});

const directory = mkdtempSync(join(tmpdir(), "spider-browser-"));
function invoke(args, input = "") {
  return new Promise((resolve, reject) => {
    const child = execFile(process.execPath, args, { cwd: directory, env, timeout: 90000 },
      (error, stdout) => error ? reject(error) : resolve(stdout));
    child.stdin.on("error", reject);
    child.stdin.end(input);
  });
}

async function trial(engine, origin, urls) {
  documents = 0;
  let pages = [];
  let launches = 0;
  let browserPages = 0;
  let start;
  if (["playwright", "crawlee"].includes(engine)) {
    start = performance.now();
    const result = JSON.parse(await invoke([join(root, "benchmarks/browser/reference.mjs"), engine, ...urls]));
    pages = result.pages;
    launches = result.launches;
    browserPages = pages.length;
    assert(launches > 0);
  } else {
    const pool = engine.startsWith("pool-");
    const strategy = engine.split("-").at(-1);
    const specs = urls.map((url) => {
      const page = { url, includeHtml: false, validate: { css: "h1.ready" } };
      if (strategy !== "http") {
        page[strategy === "auto" ? "fallbackActions" : "actions"] = [{ wait: "h1.ready", state: "attached", timeoutMs: 5000 }];
      }
      return page;
    });
    const plans = [specs.slice(0, 3), specs.slice(3)].map((pages) => JSON.stringify({ strategy, pages }));
    const files = plans.map((plan, index) => {
      const file = join(directory, index + ".json");
      writeFileSync(file, plan);
      return file;
    });
    start = performance.now();
    let reports = [];
    if (pool) {
      const out = await invoke([join(root, "renderer/browser-pool.mjs"), "--browser-origin", origin], plans.join("\n") + "\n");
      reports = out.trim().split("\n").map((line) => JSON.parse(line));
      assert.deepEqual(reports.map((r) => r.ok), [true, true]);
    } else {
      for (const file of files) reports.push(JSON.parse(await invoke([join(root, "renderer/browser.mjs"), file])));
    }
    for (const report of reports) {
      launches += report.metrics.launches;
      browserPages += report.metrics.browserPages;
      pages.push(...report.pages.map((page) => ({ url: page.url, values: page.validation.values })));
    }
    const dynamic = urls.filter((url) => url.includes("/dynamic/")).length;
    assert.equal(browserPages, strategy === "browser" ? urls.length : dynamic);
    assert.equal(launches, browserPages === 0 ? 0 : pool ? 1 : 2);
    assert.equal(documents, urls.length + (strategy === "auto" ? dynamic : 0));
  }
  const elapsedMs = Math.round(performance.now() - start);
  assert.equal(pages.length, urls.length);
  for (const [i, url] of urls.entries()) {
    assert.deepEqual(pages.filter((page) => page.url === url).map((page) => page.values), [["Notebook " + i]]);
  }
  return { engine, elapsedMs, documents, launches, browserPages, verified: pages.length };
}

try {
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  const origin = "http://127.0.0.1:" + server.address().port;
  for (const workload of ["static", "mixed"]) {
    const urls = Array.from({ length: 6 }, (_, i) =>
      origin + (workload === "mixed" && i % 3 === 2 ? "/dynamic/" : "/static/") + i);
    const engines = ["crawlee", "playwright", "browser", "auto", "pool-browser", "pool-auto"];
    if (workload === "static") engines.unshift("http");
    for (let round = 1; round <= rounds; round++) {
      for (const engine of engines) {
        const row = await trial(engine, origin, urls);
        stats.trials.push({ workload, round, ...row });
        console.error(workload, round, engine, row.elapsedMs, "ms", row.launches, "launches");
      }
      engines.push(engines.shift());
    }
  }
  console.log(JSON.stringify(stats, null, 2));
} finally {
  server.close();
  rmSync(directory, { recursive: true, force: true });
}
