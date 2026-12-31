import { readFile } from "node:fs/promises";

async function data(file) {
  return JSON.parse(
    await readFile(`../benchmarks/titles/${file}.json`, "utf8")
  );
}

const names = [
  ["spider", "Spider 0.20"],
  ["baseline", "Spider 0.19"],
  ["scrapling", "Scrapling"],
  ["lxml", "lxml"],
  ["scrapy", "Scrapy"],
  ["selectolax", "Selectolax"],
  ["cheerio", "Cheerio"],
  ["goquery", "goquery"],
  ["colly", "Colly"],
  ["rust", "Rust scraper"],
];

function titleRow({ label, stats }) {
  return `<tr><th scope="row">${label}</th><td>${(stats.median_ms / 1000).toFixed(3)}</td><td>${(stats.max_kib / 1024).toFixed(1)}</td></tr>`;
}

export async function titles(repo) {
  const [report, offers] = await Promise.all([data("titles"), data("prices")]);
  const rows = names.map(([key, label]) => {
    const stats = report.summary[key];
    if (stats.exact !== 10_000 || report.samples[key].length !== 3) {
      throw new Error(`Review timing claim for ${label}`);
    }
    return { label, stats };
  });
  rows.sort((a, b) => a.stats.median_ms - b.stats.median_ms);
  if (report.binary !== offers.spider_sha256) {
    throw new Error("The title and price tests require the same binary");
  }
  const times = offers.summary.median_ns;
  return `<section id="saved-titles" aria-label="Saved pages in Spider 0.20">
<h2>How long does it take to read 10,000 titles?</h2>
<p>All ten readers returned the expected title for every file in each of three runs. We timed startup, parsing and output on the same 107 MB of saved HTML. These times exclude the network and browser.</p>
<table class="spider-runs" aria-label="Saved title extraction on Linux">
<thead><tr><th scope="col">Reader</th><th scope="col">Median seconds</th><th scope="col">Peak RSS, MiB</th></tr></thead><tbody>${rows.map(titleRow).join("")}</tbody>
</table>
<p>Memory shows the highest child process reading across three trials. It can include memory inherited from the launcher. Three runs on a shared machine cannot resolve small differences reliably.</p>
<h3>What if the price moves?</h3>
<p>On 32 separate pages with changing labels, Spider 0.20 took ${(times["batch.recover"] / 1e6).toFixed(2)} ms in batch recovery mode. A custom in-process lxml reader took ${(times.lxml / 1e6).toFixed(2)} ms. Both were given the labels they needed, and both returned 222 correct prices and withheld 72. The lxml reader knew the page structures in advance. The Spider time includes starting a separate process.</p>
<p><a href="${repo}/tree/main/benchmarks/titles">Check both comparisons and run them locally</a></p></section>`;
}
