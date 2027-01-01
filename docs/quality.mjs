import { readFile } from "node:fs/promises";
import { associations } from "./associations.mjs";
import { directories } from "./collections-report.mjs";
import { competition } from "./competition.mjs";
import { field } from "./field.mjs";
import { iterations } from "./iterations.mjs";
import { transfer } from "./poolstore.mjs";
import { predicateOrder } from "./predicate-report.mjs";
import { readerResults } from "./reader-results.mjs";
import { latestReaders } from "./readers.mjs";
import { replay } from "./replay.mjs";
import { reserved } from "./reserved.mjs";
import { streaming } from "./streaming.mjs";
import { titles } from "./title-report.mjs";
import { unseen } from "./unseen.mjs";
import { windows } from "./windows.mjs";

const read = async (file) =>
  JSON.parse(await readFile(`../benchmarks/${file}.json`, "utf8"));

const f1 = (x) => x.f1.toFixed(4);
const rate = (x) => x.pages_per_second.toFixed(1);

const names = ["Blood Spider", "goquery", "lxml", "Scrapling", "Cheerio"];

async function catalogTable(repo) {
  const { summary } = await read("catalog/spider-0.9.0");
  const entries = names.map((name) => {
    const cells = ["parse", "reuse"].map((mode) => {
      const run = summary.results[`${name}/${mode}`];
      if (run.exact !== 200 || run.checked !== 200) {
        throw new Error(`Incomplete album catalog for ${name}`);
      }
      return `<td>${run.median_ms.toFixed(4)}</td>`;
    });
    return `<tr><th scope="row">${name}</th>${cells.join("")}</tr>`;
  });
  return `<section id="catalog" aria-label="Album catalog">
<h2>Five fields from 40 reviews</h2>
<p>All five libraries returned the same 200 values on every pass over a saved album catalog. The first column includes parsing the HTML. The second starts with a parsed document. Both include five queries for the artist, album, score and two links.</p>
<table aria-label="Catalog median in milliseconds"><thead><tr><th>Library</th><th>Parse (ms)</th><th>Reuse (ms)</th></tr></thead><tbody>${entries.join("")}</tbody></table>
<p>These medians cover 100 measured runs per mode on a shared Linux host. The Spider build was 0.9.0. The test excludes process startup, network and browser work. Results on this one layout cannot predict whole-crawl speed.</p>
<p><a href="${repo}/tree/v0.9.0/benchmarks/catalog">Inspect the labels, versions, p95 and raw samples</a></p></section>`;
}

async function reuseTable(repo) {
  const { summary, record } = await read("replay/results");
  return `<section id="replay" aria-label="Journal replay">
<h2>Extract again without a network request</h2>
<p>Spider 0.9 returned the same 100 records on every pass. Recording the journal took ${summary.record_ms.toFixed(2)} ms. After that, an offline export made zero requests. A new crawl made ${record.requests}, including the robots check.</p>
<table aria-label="One hundred saved products"><thead><tr><th>Operation</th><th>Time (ms)</th><th>Requests</th></tr></thead><tbody>
<tr><th scope="row">Record once</th><td>${summary.record_ms.toFixed(2)}</td><td>${record.requests}</td></tr>
<tr><th scope="row">Crawl</th><td>${summary.live_median_ms.toFixed(2)}</td><td>${record.requests}</td></tr>
<tr><th scope="row">Export</th><td>${summary.export_median_ms.toFixed(2)}</td><td>0</td></tr></tbody></table>
<p>The crawl and export times are medians of ten paired runs on loopback. Recording plus one export cost more than two live crawls. Export only reads the data you saved. <a href="${repo}/tree/v0.9.0/benchmarks/replay">Reproduce the measurements</a>.</p>
</section>`;
}

export async function qualityOverview(repo) {
  const [paired, fresh, timing] = await Promise.all([
    read("quality/results"),
    read("readability/results"),
    read("quality/throughput-0.9.0"),
  ]);
  const rows = [
    [
      "Readability",
      fresh.readers.spider.scores,
      fresh.readers.trafilatura.scores,
      fresh.bootstrap.f1_differences.trafilatura,
    ],
    ...[
      ["Passages", paired.snippets],
      ["Articles", paired.articles],
    ].map(([label, data]) => [
      label,
      data.live.article.scores.all,
      data.live.trafilatura_live.scores.all,
      data.comparison.trafilatura,
    ]),
  ];
  const scores = rows
    .map(
      ([label, spider, other]) =>
        `<tr><th scope="row">${label}</th><td>${f1(spider)}</td><td>${f1(other)}</td></tr>`
    )
    .join("");
  const intervals = rows
    .map(
      ([label, , , gap]) =>
        `<tr><th scope="row">${label}</th><td>${gap.low.toFixed(4)}</td><td>${gap.high.toFixed(4)}</td></tr>`
    )
    .join("");
  const live = fresh.readers.spider.scores;
  const alternative = fresh.readers.trafilatura.scores;
  const link = `${repo}/tree/v0.9.0/benchmarks`;
  return `${await readerResults(repo)}${await replay(repo)}${await titles(repo)}${await directories(repo)}${await transfer(repo)}${await predicateOrder(repo)}${await reserved(repo)}${await streaming(repo)}${await associations(repo)}${await latestReaders(repo)}${await unseen(repo)}${await windows(repo)}${await field(repo)}${await iterations(repo)}${await competition(repo)}<section id="paired" aria-label="Reader comparison for version 0.6">
<h2>Article extraction in 0.6</h2>
<p>Spider 0.7, 0.8 and 0.9 reproduced the complete 0.6 text and status on all 1,333 pages. The scores below come from the frozen 0.6 comparison. We timed both readers again for 0.9.</p>
<p>We froze Spider before testing it on 134 new Readability pages. Spider kept less unrelated text. Trafilatura 2.4 retained more of the reference and returned text on every page. The difference in F1 on these pages is too small to call a winner.</p>
<table aria-label="Reader F1 for Spider 0.6"><thead><tr><th>Test</th><th>Spider</th><th>Trafilatura</th></tr></thead><tbody>${scores}</tbody></table>
<p>On those new pages Spider scored ${live.precision.toFixed(4)} precision and ${live.recall.toFixed(4)} recall. Trafilatura scored ${alternative.precision.toFixed(4)} and ${alternative.recall.toFixed(4)}. Spider abstained on ${live.abstained} pages. The reference is the expected output of Go Readability, which can favor its editorial choices.</p>
<p>The other two sets informed development. The 1,018 multilingual pages check required and unwanted passages. The 181 Scrapinghub articles and the Readability pages compare sequences of four words. Compare readers within each row. The tasks use different scoring rules.</p>
<details><summary>How certain are the differences?</summary>
<p>Each row shows the bounds of a 95% paired bootstrap interval for Spider F1 minus Trafilatura F1. An interval crossing zero leaves the ranking uncertain. Resampling cannot remove the effect of developing against the same pages.</p>
<table aria-label="F1 differences for Spider 0.6"><thead><tr><th>Test</th><th>Lower</th><th>Upper</th></tr></thead><tbody>${intervals}</tbody></table></details>
<p>Across six timed passes on the 181 articles, Spider 0.9 processed ${rate(timing.results.article)} pages/s and Trafilatura ${rate(timing.results.trafilatura_live)}. These medians include a fresh CLI process per Spider page. Python reused its interpreter. Both read local files, and every pass reproduced the scored output.</p>
<p><a href="${link}/readability">Check the fresh fixtures</a> · <a href="${link}/quality">Reproduce the paired tests and timing</a></p></section>${await catalogTable(repo)}${await reuseTable(repo)}`;
}
