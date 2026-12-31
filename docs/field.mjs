import { readFile } from "node:fs/promises";

const read = async (name) =>
  JSON.parse(
    await readFile(`../benchmarks/field/results/${name}.json`, "utf8")
  );

const readers = [
  ["spider", "Spider 0.12"],
  ["baseline", "Spider 0.11"],
  ["scrapling", "Scrapling"],
  ["scrapy", "Scrapy"],
  ["selectolax", "Selectolax"],
  ["lxml", "lxml"],
  ["cheerio", "Cheerio"],
  ["colly", "Colly"],
  ["goquery", "goquery"],
  ["rust", "Rust scraper"],
];

function timingRows(summary) {
  return readers
    .map(([key, name]) => ({ name, ...summary[key] }))
    .sort((a, b) => a.median_ms - b.median_ms)
    .map(
      ({ name, exact, median_ms: ms }) =>
        `<tr><th scope="row">${name}</th><td>${exact.toLocaleString("en-US")}</td><td>${(ms / 1000).toFixed(3)}</td></tr>`
    )
    .join("");
}

function networkRows(summary) {
  return [
    ["current", "Spider 0.12"],
    ["old", "Spider 0.11"],
    ["aiohttp-lxml", "aiohttp + lxml"],
  ]
    .map(([key, name]) => {
      const rate = (scheme) =>
        Math.round(summary[`${scheme}-${key}`].pages_per_second);
      return `<tr><th scope="row">${name}</th><td>${rate("http")}</td><td>${rate("https")}</td></tr>`;
    })
    .join("");
}

function browserRows({ trials, rounds }) {
  return [
    ["pool-auto", "Spider auto"],
    ["pool-browser", "Spider browser"],
    ["playwright", "Playwright"],
    ["crawlee", "Crawlee"],
  ]
    .map(([key, name]) => {
      const runs = trials
        .filter((r) => r.engine === key && r.workload === "mixed")
        .sort((a, b) => a.elapsedMs - b.elapsedMs);
      if (
        runs.length !== rounds ||
        runs.some((r) => r.verified !== 6) ||
        rounds !== 3
      ) {
        throw new Error("Incomplete mixed rendering results");
      }
      return `<tr><th scope="row">${name}</th><td>${runs[1].browserPages}</td><td>${(runs[1].elapsedMs / 1000).toFixed(2)}</td></tr>`;
    })
    .join("");
}

export async function field(repo) {
  const [titles, queue, client, language, browser] = await Promise.all(
    ["field", "million", "peer", "languages", "browser"].map(read)
  );
  const repeat = await read("repeat-peer");
  const spider = language.runs.native.scores.all;
  const other = language.runs.trafilatura.scores.all;
  if (
    queue.unique !== 1_000_000 ||
    queue.binary !== titles.binary ||
    language.runs.native.sha256 !== titles.binary ||
    client.sha256.current !== titles.binary
  ) {
    throw new Error("Inconsistent Spider builds in the comparison");
  }
  return `<section id="field" aria-label="Spider 0.12 measurements">
<h2>How does Spider 0.12 perform?</h2>
<p>The answer depends on the task. We measured saved HTML, article text, queue imports, local crawls and selective rendering separately. Each timing table shows medians of three runs on a shared Linux host.</p>
<h3>10,000 saved pages</h3>
<p>Each process read the same JSON Lines stream and returned one title per Rust documentation page. Time includes startup, parsing and output. Most pages share a layout. This test measures a single selector.</p>
<table aria-label="Titles extracted from Rust documentation"><thead><tr><th>Reader</th><th>Exact</th><th>Time (s)</th></tr></thead><tbody>${timingRows(titles.summary)}</tbody></table>
<h3>1,018 articles in 28 languages</h3>
<p>Spider scored ${spider.f1.toFixed(4)} F1 on labeled passages. Trafilatura scored ${other.f1.toFixed(4)}. Spider missed ${spider.fn} wanted passages and kept ${spider.fp} unwanted ones. Trafilatura missed ${other.fn} and kept ${other.fp}. Both projects have used these pages during development. German accounts for 689 pages.</p>
<h3>One million queued URLs</h3>
<p>Spider took ${(queue.enqueue_ns / 1e9).toFixed(2)} seconds to import 1.1 million entries, including 100,000 duplicates. It kept one million pending URLs and used ${(queue.peak_kib / 1024).toFixed(1)} MiB of peak resident memory. This test ended before any downloads.</p>
<h3>1,000 pages per crawl</h3>
<p>Each client fetched the same local site with up to four concurrent requests. Each result includes startup, a robots check and verification of every heading. The table shows pages per second. Higher is faster.</p>
<table aria-label="Local crawl pages per second"><thead><tr><th>Client</th><th>HTTP</th><th>HTTPS</th></tr></thead><tbody>${networkRows(client.summary)}</tbody></table>
<p>A nine-round repeat changed the ranking on both transports. Spider 0.12 reached ${Math.round(repeat.summary["http-current"].pages_per_second)} HTTP and ${Math.round(repeat.summary["https-current"].pages_per_second)} HTTPS pages per second. The Python client reached ${Math.round(repeat.summary["http-aiohttp-lxml"].pages_per_second)} and ${Math.round(repeat.summary["https-aiohttp-lxml"].pages_per_second)} respectively.</p>
<p>The Python client writes simpler records and starts another request whenever one finishes. Spider processes batches and preserves discovery order. These local rates cannot predict throughput on a remote site.</p>
<h3>Six pages with two JavaScript updates</h3>
<p>All four drivers read every expected value. Spider reused a Chromium process across two plans. Auto mode tried HTTP first, so the two pages that needed scripts each received an extra request.</p>
<table aria-label="Mixed browser workload"><thead><tr><th>Driver</th><th>Rendered</th><th>Time (s)</th></tr></thead><tbody>${browserRows(browser)}</tbody></table>
<p><a href="${repo}/tree/v0.12.0/benchmarks/field">Inspect versions, memory samples, recovery tests and all runs</a></p></section>`;
}
