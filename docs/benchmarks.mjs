import { readFile, writeFile } from "node:fs/promises";
import { articleComparison } from "./article-benchmarks.mjs";

import { qualityOverview } from "./quality.mjs";
import { writeReport } from "./report.mjs";

const workloads = [
  { id: "small", label: "30 titles", size: 30, mode: "text" },
  { id: "titles", label: "1,000 titles", size: 1000, mode: "text" },
  { id: "href", label: "1,000 hrefs", size: 1000, mode: "href" },
];
const measures = [
  { key: "median_ms", label: "Warm median" },
  { key: "p95_ms", label: "Warm p95" },
  { key: "cold_median_ms", label: "Cold median" },
];
const engines = [
  "Blood Spider",
  "Scrapling",
  "Beautiful Soup",
  "lxml",
  "Cheerio",
  "goquery",
];
const number = new Intl.NumberFormat("en-US");

function validate(rows, report, small) {
  if (
    rows.length !== engines.length ||
    !engines.every((name) => rows.some((row) => row.name === name))
  ) {
    throw new Error("A benchmark requires one row per engine.");
  }
  for (const row of rows) {
    if (
      row.sha256 !== rows[0].sha256 ||
      row.bytes !== rows[0].bytes ||
      row.warm_ns.length !== report.batches * report.samples ||
      row.cold_ns.length !== (small ? report.batches : 0)
    ) {
      throw new Error(`Incomplete or inconsistent fixture for ${row.name}`);
    }
  }
}

function graph(rows, key, label, workload) {
  const sorted = rows.toSorted((a, b) => a[key] - b[key]);
  const max = sorted.at(-1)[key];
  const lines = sorted
    .map((row) => {
      if (!Number.isFinite(row[key]) || row[key] <= 0) {
        throw new Error(`Missing timing for ${row.name}`);
      }
      const width = ((100 * row[key]) / max).toFixed(6);
      return `<li class="reading ${row.name === "Blood Spider" ? "spider-time" : ""}">
    <span class="engine">${row.name}</span>
    <div class="track" aria-hidden="true"><div class="elapsed" style="width:${width}%"></div></div>
    <span class="duration">${row[key].toFixed(4)} <small>ms</small></span>
   </li>`;
    })
    .join("");
  const count =
    key === "cold_median_ms" ? rows[0].cold_ns.length : rows[0].warm_ns.length;
  const unit = key === "cold_median_ms" ? "processes" : "samples";
  const visible = workload.id === "titles" && key === "median_ms";
  return `<div data-series="${workload.id}" data-stat="${key}" ${visible ? "" : "hidden"}>
  <div class="plot-key"><strong>${label} · ${workload.label}</strong><span>${number.format(rows[0].bytes)} bytes · ${count} ${unit} per library</span></div>
  <ol class="plot" aria-label="${label} in milliseconds, ${workload.label}">${lines}</ol></div>`;
}

function plots(report) {
  return workloads
    .map((workload) => {
      const rows = report.results.filter(
        (row) => row.size === workload.size && row.mode === workload.mode
      );
      const small = workload.size === 30;
      validate(rows, report, small);
      return measures
        .filter((m) => small || m.key !== "cold_median_ms")
        .map((m) => graph(rows, m.key, m.label, workload))
        .join("");
    })
    .join("");
}
async function accuracyTable(repo, icon) {
  const raw = await readFile("../benchmarks/departures.json", "utf8");
  const { runs } = JSON.parse(raw);
  await writeFile("dist/departures.json", raw);
  const platforms = [false, true].map((witness) => {
    const counts = ["spider 0.4.0", "spider 0.5.0"].map((version) => {
      const { counts: result } = runs[version].find(
        (r) => r.threshold === 75 && r.witness === witness
      );
      if (
        result.correct + result.withheld !== 12 ||
        result.rejected !== 6 ||
        result.wrong
      ) {
        throw new Error("Review the platform measurements");
      }
      return result.correct;
    });
    return [witness ? "Rail with witness" : "Rail", 12, ...counts];
  });
  const rows = [
    ["Catalog", 96, 96, 96],
    ["Schedule", 16, 12, 12],
    ["Price", 13, 10, 10],
    ...platforms,
  ].map(
    ([task, valid, previous, current]) =>
      `<tr><th scope="row">${task}</th><td>${valid}</td><td>${previous}</td><td>${current}</td></tr>`
  );
  return `<section aria-labelledby="accuracy">
    <h2 id="accuracy"><a href="#accuracy">Extraction accuracy</a></h2>
    <p>How many correct values can you publish without review? Both versions ran with <code>--recover-at 75</code>. They returned no wrong answers on these local fixtures. The gap between correct and valid counts shows how many updates still needed review.</p>
    <table class="spider-runs" aria-label="Correct values by version">
      <thead><tr><th scope="col">Fixture</th><th scope="col">Valid</th><th scope="col">0.4 correct</th><th scope="col">0.5 correct</th></tr></thead>
      <tbody>${rows.join("")}</tbody>
    </table>
    <p>We developed the matcher using the catalog, schedule and price cases. We held back the rail pages for the first 0.4 run, then used them to check changes in 0.5. A witness must uniquely identify a proposed replacement. In 0.5 that prevented three additional updates when the second selector disappeared or matched multiple elements. Both rail runs rejected six invalid or ambiguous values.</p>
    <p>In a separate <a href="${repo}/blob/main/benchmarks/columns.py">column test</a>, we rearranged four numeric fields in every possible order across three rows. Spider 0.4 returned 216 incorrect values out of 288. Spider 0.5 withheld those 216 by default. With recovery at 75, it returned all 288 correctly. The test uses simple tables with unique headers and stable row keys.</p>
    <p>On the same 16 schedule revisions, Scrapling 0.5.4 with adaptive CSS returned six correct times and six wrong times. It left four empty. All six mistakes came from selectors that still matched. These counts describe one schema and its fixtures.</p>
    <div class="resources"><a href="departures.json">Platform results (JSON) ${icon("up")}</a><a href="${repo}/blob/main/benchmarks/real_spider/schedules.md">Every schedule result ${icon("up")}</a><a href="adaptive.html">How recovery works ${icon("up")}</a></div>
  </section>`;
}

async function workerTable(repo, icon) {
  const data = JSON.parse(
    await readFile("../benchmarks/throughput/results.json", "utf8")
  );
  const rows = ["one-shot-1", "persistent-1", "one-shot-4", "persistent-4"].map(
    (key) => {
      const stats = data.summary[key];
      if (data.samples[key].length !== 20 || !(stats.median_peak_kib > 0)) {
        throw new Error(`Missing measurements for ${key}`);
      }
      const mode = key.startsWith("persistent") ? "Persistent" : "One-shot";
      return `<tr><th scope="row">${mode} · ${key.at(-1)}</th><td>${stats.seeds_per_s.toFixed(2)}</td><td>${(stats.p95_ms / 1000).toFixed(2)}</td><td>${(stats.median_peak_kib / 1024).toFixed(1)}</td></tr>`;
    }
  );
  return `<section aria-labelledby="workers">
   <h2 id="workers"><a href="#workers">Pipeline workers</a></h2>
   <p>One or four worker slots process 128 seeds with eight products each. Each run verifies all 1,024 records. The local server closes every connection. A persistent slot reuses a native process across seeds.</p>
   <table class="spider-runs" aria-label="Pipeline performance">
    <thead><tr><th scope="col">Mode · slots</th><th scope="col">Seeds/s</th><th scope="col">p95 (s)</th><th scope="col">RSS (MiB)</th></tr></thead>
    <tbody>${rows.join("")}</tbody>
   </table>
   <p>Rate is the median over 20 shuffled runs. The p95 is the second slowest batch. RSS is the median sampled peak across three separate runs of the scheduler and its children. A sample can miss short processes and count shared pages twice. The longer runs cover 2,048 seeds with persistent workers.</p>
   <div class="resources"><a href="${repo}/tree/main/benchmarks/throughput">Memory traces and method ${icon("up")}</a><a href="pipeline.html">Run a queue ${icon("up")}</a></div>
  </section>`;
}

async function spiderTable(repo, icon) {
  const raw = await readFile("../benchmarks/real_spider/results.json", "utf8");
  const data = JSON.parse(raw);
  const cases = [
    ["https-pool", "Spider 0.4 · pooled"],
    ["https-baseline-pool", "Spider 0.3 · pooled"],
    ["https-current", "Spider 0.4 · default"],
    ["https-baseline", "Spider 0.3 · default"],
    ["https-scrapling", "Scrapling 0.5.4"],
  ];
  const rows = cases.map(([key, name]) => {
    const { cold_ms, request_span_ms, connections } = data.summary[key];
    if (
      !(
        cold_ms > request_span_ms &&
        request_span_ms > 0 &&
        connections >= 1 &&
        data.samples[key].length === 11
      )
    ) {
      throw new Error(`Missing HTTPS timings for ${name}`);
    }
    return `<tr><th scope="row">${name}</th><td>${cold_ms.toFixed(3)}</td><td>${request_span_ms.toFixed(3)}</td><td>${connections}</td></tr>`;
  });
  await writeFile("dist/spiders.json", raw);
  return `<section aria-labelledby="https">
    <h2 id="https"><a href="#https">HTTPS with connection reuse</a></h2>
    <p>Each crawler requests a robots file, an index and 24 product pages from a local HTTPS server. The harness checks all 720 titles and their source URLs in order. Each row shows medians from 11 fresh processes with one active request at a time.</p>
    <table class="spider-runs" aria-label="Sequential HTTPS crawls">
     <thead><tr><th scope="col">Client</th><th scope="col">Process (ms)</th><th scope="col">Span (ms)</th><th scope="col">Sockets</th></tr></thead>
     <tbody>${rows.join("")}</tbody>
    </table>
    <div class="resources"><a href="spiders.json">All HTTP and HTTPS data (JSON) ${icon("up")}</a><a href="${repo}/tree/main/benchmarks/real_spider">Run the experiment ${icon("up")}</a></div>
    <div class="method">
     <p><strong>Process</strong> includes imports, TLS, crawling, output and exit. <strong>Span</strong> runs from the first to the last request arriving at the server. It excludes startup, the initial handshake and the last response. <strong>Sockets</strong> counts accepted connections.</p>
     <p>Both Spider versions can <a href="https.html">reuse TLS connections</a> with a separate libcurl helper. The default starts curl for each request. Scrapling uses its Spider scheduler and a shared HTTP session. Python startup and scheduler waits contribute to the elapsed time. Network latency, parallelism and browser rendering can change the results.</p>
    </div>
  </section>`;
}

async function crawlTable(repo, icon, esc) {
  const raw = await readFile("../benchmarks/crawl-results.json", "utf8");
  const data = JSON.parse(raw);
  const rows = Object.entries(data.median_ms)
    .sort((a, b) => a[1] - b[1])
    .map(([name, ms]) => {
      if (data.cold_ns[name].length !== data.trials || !(ms > 0)) {
        throw new Error(`Invalid crawl timings for ${name}`);
      }
      return `<tr><th scope="row">${esc(name)}</th><td>${ms.toFixed(3)}</td></tr>`;
    });
  await writeFile("dist/crawl-results.json", raw);
  return `<section aria-labelledby="crawl">
    <h2 id="crawl"><a href="#crawl">HTTP without keep-alive · 0.4</a></h2>
    <div class="loopback">
     <div><table aria-label="Time per complete local crawl">
      <thead><tr><th scope="col">Client stack</th><th scope="col">Median (ms)</th></tr></thead>
      <tbody>${rows.join("")}</tbody>
     </table>
     <div class="resources"><a href="crawl-results.json">Crawl data (JSON) ${icon("up")}</a><a href="${repo}/blob/main/benchmarks/crawl.py">Crawl source ${icon("up")}</a></div></div>
     <div class="crawl-copy"><p>Each time covers a complete local crawl, including process startup and output. After one practice run, the harness timed ${data.trials} fresh processes per stack. Each client made ${data.requests} sequential requests for <code>robots.txt</code>, the index, and ${data.pages} product pages. The harness checked the request order and all ${data.values} titles in sequence.</p>
     <p>Blood Spider runs the full CLI, uses the native HTTP client on a server that closes each connection, and emits row diagnostics. The other clients use short drivers that return title arrays. The Python script uses urllib for requests and Scrapling only for selection. These results compare complete clients, including their different output formats.</p></div>
    </div>
  </section>`;
}
export async function benchmarks(repo, icon, esc) {
  const raw = await readFile("../benchmarks/results.json", "utf8");
  const report = JSON.parse(raw);
  const chart = plots(report);
  await writeReport(repo, report, esc);
  await writeFile("dist/results.json", raw);
  const buttons = workloads
    .map(
      (w) =>
        `<button type="button" data-workload="${w.id}" aria-pressed="${w.id === "titles"}">${w.label}</button>`
    )
    .join("");
  const metrics = measures
    .map(
      (m) =>
        `<option value="${m.key}" ${m.key === "cold_median_ms" ? "disabled" : ""}>${m.label}</option>`
    )
    .join("");
  const versions = Object.entries(report.versions)
    .map(
      ([name, version]) =>
        `<div><dt>${esc(name)}</dt><dd>${esc(version)}</dd></div>`
    )
    .join("");
  return `<article class="bench">
 <div class="eyebrow"><span class="slashes"></span>Blood Spider <i>/</i> Benchmarks</div>
 <h1>Benchmarks</h1>
 <p><a href="report.html">Read the offline report on extraction accuracy and speed ${icon("up")}</a></p>
 <p>Compare <a href="#readers">article and mixed-page readers</a>, <a href="#articles">earlier article tests</a>, <a href="#selectors">selectors</a>, <a href="#accuracy">field accuracy</a>, <a href="#workers">pipeline workers</a> or <a href="#https">HTTPS crawls</a>.</p>
 ${await qualityOverview(repo)}
 ${await articleComparison(repo, esc)}
 <h2 id="selectors"><a href="#selectors">Selector speed · 0.4</a></h2>
 <p>The selector chart shows how long six libraries take to parse the same local HTML and extract link text or <code>href</code> attributes with <code>article.product a.title</code>.</p>
 <section class="comparison" aria-label="Compare libraries">
  <div class="settings">
   <div class="workload" role="group" aria-label="Workload">${buttons}</div>
   <label class="measure">Metric <select id="measure" aria-describedby="cold-note">${metrics}</select></label>
  </div>
  <div aria-live="polite">${chart}</div>
  <div class="chart-note"><span>Shorter bars mean less time.</span><span id="cold-note">Cold median is available for 30 titles only.</span></div>
 </section>
 <div class="resources"><a href="results.json">Open data (JSON) ${icon("up")}</a>
 <a href="${repo}/blob/main/benchmarks/run.py">View benchmark source ${icon("up")}</a></div>
 ${await accuracyTable(repo, icon)}
 ${await workerTable(repo, icon)}
 ${await spiderTable(repo, icon)}
 ${await crawlTable(repo, icon, esc)}
 <div class="method">
 <h2 id="method"><a href="#method">How the selector test works</a></h2>
 <p>Each library receives identical UTF-8 HTML for a given workload. The fixture contains product links with accented text and escaped ampersands, plus a link outside the product list. The runner checks every returned string in order and rejects a run if the results differ.</p>
 <p><strong>Warm timings</strong> include parsing, CSS selection, and collecting the values. The worker reads the file before starting the timer and writes JSON after stopping it. Each of ${report.batches} batches shuffles the library order and starts a worker per library. The runner discards the first ${report.warmup} iterations and keeps the next ${report.samples} per batch.</p>
 <p>The warm median is the middle of the sorted timings, averaging the middle pair for an even count. The 95th percentile (p95) is observation ${Math.ceil(report.batches * report.samples * 0.95)} of ${report.batches * report.samples} in ascending order.</p>
 <p><strong>Cold median</strong> measures a separate process for each of ${report.batches} runs on the 30-title fixture. The timer includes process startup, imports, file reading, one extraction, JSON output, and process exit. The operating system may cache files between runs.</p>
 <h2 id="limits"><a href="#limits">Limits of the selector test</a></h2>
 <p>These results describe one machine, one selector, and generated product pages. They exclude network requests, browser rendering, crawling, and selector drift checks. Different documents, library versions, system load, and parser settings can change the ordering.</p>
 <p>Beautiful Soup uses the lxml parser. The separate lxml worker uses its HTML and CSS selector APIs directly. Blood Spider calls <code>select_values</code> in a release build. The <a href="${repo}/tree/main/benchmarks">worker sources</a> show each implementation.</p>
 <p>See the <a href="${repo}/tree/main/benchmarks#readme">benchmark protocol</a> for reproduction steps and a separate crawl test against a local server.</p>
 <h2 id="environment"><a href="#environment">Test environment</a></h2>
 <p>${esc(report.cpu)} · ${esc(report.platform)}</p>
 <dl class="versions">${versions}</dl>
 </div></article>`;
}
