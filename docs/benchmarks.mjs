import { readFile, writeFile } from "node:fs/promises";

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
    <h2 id="crawl"><a href="#crawl">Loopback crawl</a></h2>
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
 <h1>Selector benchmarks</h1>
 <p>Compare how long six libraries take to parse the same local HTML and extract link text or <code>href</code> attributes with <code>article.product a.title</code>.</p>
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
