import { readFile, writeFile } from "node:fs/promises";

import { qualityOverview } from "./quality.mjs";

const read = (file) => readFile(file, "utf8");
const time = /^\d{2}:\d{2}$/u;

function score(name, labels, esc) {
  const answers = ["correct", "wrong", "withheld"].map(
    (label) => labels.filter((v) => v === label).length
  );
  const bars = answers
    .map((n, i) =>
      n
        ? `<i class="${["hit", "wrong", "miss"][i]}" style="flex:${n}"></i>`
        : ""
    )
    .join("");
  const [correct, wrong, withheld] = answers;
  return `<div class="score"><div class="values"><b>${esc(name)}</b><span>${correct} correct · ${wrong} wrong · ${withheld} missing</span></div><div class="track" aria-hidden="true">${bars}</div></div>`;
}

function schedules(source, esc) {
  const matrix = source
    .split("\n")
    .filter((line) => line.startsWith("| "))
    .map((line) =>
      line
        .split("|")
        .slice(1, -1)
        .map((s) => s.trim().replaceAll("**", ""))
    )
    .filter((row) => time.test(row[1]));
  if (matrix.length !== 16 || matrix.some((row) => row.length !== 7)) {
    throw new Error("Missing event results");
  }
  function outcome(row, col) {
    if (row[col] === "—") {
      return "withheld";
    }
    return row[col] === row[1] ? "correct" : "wrong";
  }
  const scores = [
    [2, "Spider 0.4"],
    [3, "Spider 0.3"],
    [5, "Scrapling adaptive"],
    [6, "Scrapling direct"],
  ]
    .map(([column, name]) =>
      score(
        name,
        matrix.map((row) => outcome(row, column)),
        esc
      )
    )
    .join("");
  const cases = matrix
    .map(
      (row) =>
        `<tr><th scope="row">${esc(row[0])}</th><td>${esc(row[1])}</td>${[3, 2].map((col) => `<td class="${outcome(row, col)}">${esc(row[col])}</td>`).join("")}</tr>`
    )
    .join("");
  return `${scores}<details><summary>Compare all 16 outcomes</summary><table><thead><tr><th>Change</th><th>Start</th><th>0.3</th><th>0.4</th></tr></thead><tbody>${cases}</tbody></table></details>`;
}

function timings(report, esc) {
  const rows = report.results
    .filter((row) => row.size === 1000 && row.mode === "text")
    .sort((a, b) => a.median_ms - b.median_ms);
  const maximum = rows.at(-1).median_ms;
  return rows
    .map(
      (row) =>
        `<div class="row"><div>${esc(row.name)}</div><b>${row.median_ms.toFixed(4)}</b><div class="line" aria-hidden="true"><i style="width:${(100 * row.median_ms) / maximum}%"></i></div></div>`
    )
    .join("");
}

const benchmark = async (path) =>
  JSON.parse(await read(`../benchmarks/${path}.json`));

function articleRow(label, { scores }) {
  return `<tr><th scope="row">${label}</th>${["test", "dev", "all"].map((split) => `<td>${scores[split].f1.toFixed(3)}</td>`).join("")}</tr>`;
}

function articles({ live, archived, revision, bootstrap }, link, esc) {
  const { article, markdown, trafilatura_live: trafilatura } = live;
  const { test } = article.scores;
  const upstream = `https://github.com/scrapinghub/article-extraction-benchmark/tree/${esc(revision)}`;
  const intervals = bootstrap.test_f1_differences;
  const fresh = intervals.trafilatura_live;
  const saved = intervals.rs_trafilatura;
  const archive = Object.entries(archived)
    .sort(([, a], [, b]) => b.scores.test.f1 - a.scores.test.f1)
    .slice(0, 3)
    .map(([name, run]) =>
      articleRow(
        name === "trafilatura" ? `Trafilatura ${esc(run.version)}` : esc(name),
        run
      )
    )
    .join("");
  return `<h2>Earlier results for Spider 0.5</h2>
<p>On the first run over 116 held-out pages, Spider 0.5 scored <strong>${test.f1.toFixed(3)} F1</strong> and Trafilatura scored <strong>${trafilatura.scores.test.f1.toFixed(3)}</strong>. Spider matched the reference word for word on ${Math.round(test.accuracy * 116)} pages and Trafilatura on ${Math.round(trafilatura.scores.test.accuracy * 116)}. This comparison ignores punctuation and spacing.</p>
<dl>
<div><dt>Precision</dt><dd>${(test.precision * 100).toFixed(1)}%</dd></div>
<div><dt>Recall</dt><dd>${(test.recall * 100).toFixed(1)}%</dd></div>
<div><dt>No text</dt><dd>${test.empty} / 116</dd></div>
</dl>
<p>Precision measures the share of Spider’s four-word sequences that appear in the reference. Recall measures the share of reference sequences Spider kept. F1 is the harmonic mean of these page averages. Pages with no output count as zero recall. The benchmark omits them from average precision.</p>
<nav aria-label="Jump to results"><a href="#review">Revised scores</a><a href="#snippets">28 languages</a><a href="#speed">Speed</a><a href="#columns">Moved fields</a><a href="#history">v0.4 results</a></nav>
<section><h2>First test on Scrapinghub</h2>
<p>We developed the reader on 65 pages from <a href="${upstream}">Scrapinghub’s benchmark</a> and held out the remaining 116 for the first test. The overall score includes both sets.</p>
<table aria-label="Article extraction F1">
<thead><tr><th>Fresh runs · F1</th><th>Test</th><th>Dev</th><th>All</th></tr></thead>
<tbody>
${articleRow("Spider 0.5 article", article)}
${articleRow(`Trafilatura ${esc(trafilatura.version)}`, trafilatura)}
${articleRow("Spider 0.4 Markdown", markdown)}
</tbody>
<tbody><tr><th class="group" colspan="4" scope="rowgroup">Top three archived outputs by test F1</th></tr>
${archive}</tbody></table>
<p>The fresh runs used the same saved HTML. We ran <code>article --text</code> for Spider 0.5 and disabled comments in Trafilatura. Spider 0.4’s <code>markdown</code> converts the whole page, including navigation.</p>
<p>We rescored ${Object.keys(archived).length} sets of saved outputs from Scrapinghub. Three scored higher than Spider on the test pages. We held these pages back for Spider’s first run. Other readers may have used those pages during development.</p>
<p>We subtracted each reader’s test F1 from Spider’s and estimated 95% intervals with 10,000 paired bootstrap samples. Both intervals include zero, so this test leaves the ranking uncertain.</p>
<table aria-label="Held-out F1 differences"><thead><tr><th>Comparison</th><th>Gap</th><th>95% interval</th></tr></thead><tbody>
<tr><th scope="row">Trafilatura (fresh)</th><td>${fresh.delta.toFixed(3)}</td><td class="interval">${fresh.low.toFixed(3)} to ${fresh.high.toFixed(3)}</td></tr>
<tr><th scope="row">rs_trafilatura (archive)</th><td>${saved.delta.toFixed(3)}</td><td class="interval">${saved.low.toFixed(3)} to ${saved.high.toFixed(3)}</td></tr>
</tbody></table>
<p><a href="${link}/articles">See all readers and reproduce the comparison</a></p></section>`;
}

function review(first, revised, link) {
  const { article } = revised.live;
  const { test } = article.scores;
  return `<section id="review"><h2>After reviewing the errors</h2>
<p>We revised Spider after seeing the results on all 181 Scrapinghub pages. We ran the final reader on those same pages. Only the first test was blind.</p>
<table aria-label="Spider F1 before and after review">
<thead><tr><th>Spider F1</th><th>116 pages</th><th>Dev</th><th>All</th></tr></thead>
<tbody>
${articleRow("First run", first.live.article)}
${articleRow("Revised", article)}
</tbody></table>
<p>The final reader returned text on ${116 - test.empty} of the original 116 test pages and matched the reference words exactly on ${Math.round(test.accuracy * 116)}.</p>
<p><a href="${link}/articles/reviewed.json">See the revised page counts</a></p></section>`;
}

function snippets({ live, bootstrap }) {
  const rows = [
    ["Spider 0.5", live.article.scores.all],
    ["Trafilatura", live.trafilatura_live.scores.all],
  ]
    .map(
      ([name, run]) =>
        `<tr><th scope="row">${name}</th><td>${run.f1.toFixed(4)}</td><td>${run.fn}</td><td>${run.fp}</td></tr>`
    )
    .join("");
  const { empty, abstained, errors } = live.article.scores.all;
  return `<section id="snippets"><h2>First test in 28 languages</h2>
<p>Trafilatura’s own test suite marks 2,979 passages to keep and 2,810 to exclude across 1,018 pages. We ran Spider and Trafilatura 2.4.0 on these files before using any of them to tune Spider. German accounts for 689 pages and English for 170.</p>
<table aria-label="Multilingual passage scores"><thead><tr><th>Reader</th><th>F1</th><th>Missed</th><th>Extra</th></tr></thead><tbody>${rows}</tbody></table>
<p>“Missed” counts required passages left out. “Extra” counts unwanted passages kept. Spider returned no text on ${empty} pages, including ${abstained} abstentions and ${errors} errors. Trafilatura returned text for every page.</p>
<p>Trafilatura scored higher on this test. The F1 difference (Spider minus Trafilatura) was ${bootstrap.delta.toFixed(4)}, with a 95% paired bootstrap interval of ${bootstrap.low.toFixed(4)} to ${bootstrap.high.toFixed(4)}. This test pools passage counts across pages, so its F1 scores aren’t directly comparable with Scrapinghub’s.</p>
</section>`;
}

function reviewedSnippets({ live, comparison }, link) {
  const { article, trafilatura_live: trafilatura } = live;
  const { dev, test: evaluation } = article.scores;
  const { first, trafilatura: other } = comparison;
  const rows = [
    ["Spider 0.5", article.scores],
    ["Trafilatura", trafilatura.scores],
  ]
    .map(
      ([name, run]) =>
        `<tr><th scope="row">${name}</th>${["test", "dev", "all"].map((split) => `<td>${run[split].f1.toFixed(4)}</td>`).join("")}</tr>`
    )
    .join("");
  return `<section id="snippet-review"><h2>Recheck on 630 pages</h2>
<p>We split the pages by hostname, used ${dev.pages} for development, and evaluated both readers on the remaining ${evaluation.pages}. We knew the overall result before the split but had not reviewed those ${evaluation.pages} pages individually.</p>
<table aria-label="Passage F1 after review"><thead><tr><th>Reader</th><th>Test</th><th>Dev</th><th>All</th></tr></thead><tbody>${rows}</tbody></table>
<p>On those ${evaluation.pages} pages, Spider’s F1 rose by ${first.delta.toFixed(4)}. It returned no text on ${evaluation.empty} pages, including ${evaluation.abstained} abstentions and one error.</p>
<p>Spider’s F1 minus Trafilatura’s was ${other.delta.toFixed(4)}. The 95% paired bootstrap interval of ${other.low.toFixed(4)} to ${other.high.toFixed(4)} includes zero, so the ranking on this subset remains uncertain.</p>
<p><a href="${link}/snippets">Review both passage tests</a></p></section>`;
}

function articleSpeed(first, revised) {
  const rows = [
    ["Spider · first", first.results.article],
    ["Trafilatura · first", first.results.trafilatura_live],
    ["Spider · final", revised.results.article],
    ["Trafilatura · rerun", revised.results.trafilatura_live],
  ]
    .map(
      ([name, run]) =>
        `<tr><th scope="row">${name}</th><td>${run.median_ms.toFixed(1)}</td><td>${run.pages_per_second.toFixed(1)}</td></tr>`
    )
    .join("");
  return `<section id="speed"><h2>Time to read ${first.pages} articles</h2>
<p>The readers processed the saved Scrapinghub pages sequentially on one Linux host. Both rounds used the median of ${first.measured.length} passes after one warmup. We timed Trafilatura again alongside the revised reader because host load can vary.</p>
<table><thead><tr><th>Reader</th><th>Pass (ms)</th><th>Pages/s</th></tr></thead><tbody>${rows}</tbody></table>
<p>Both timers include file reads. Spider started a new process for every file and wrote to standard output. Trafilatura stayed in one Python process. We checked each reader’s output against its own accuracy run.</p></section>`;
}

function columns(data, link) {
  const rows = [
    ["0.4 strict", data["spider 0.4.0"].strict],
    ["0.4 at 75", data["spider 0.4.0"].recover],
    ["0.5 strict", data["spider 0.5.0"].strict],
    ["0.5 at 75", data["spider 0.5.0"].recover],
  ]
    .map(
      ([name, result]) =>
        `<tr><th scope="row">${name}</th><td>${result.correct}</td><td>${result.wrong}</td><td>${result.withheld}</td></tr>`
    )
    .join("");
  return `<section id="columns"><h2>When tax and shipping swap places</h2>
<p>If shipping replaces tax in the third column, the old selector still returns a number. To catch a wrong value, Spider 0.5 checks the heading it saved for that field.</p>
<p>We tried all 24 orders of four columns, reversed the three rows, and changed every amount. That gave us 288 values to check.</p>
<table><thead><tr><th>Spider</th><th>Correct</th><th>Wrong</th><th>Withheld</th></tr></thead><tbody>${rows}</tbody></table>
<p>Strict mode left 216 moved values for review in 0.5. With <code>--recover-at 75</code>, Spider followed each unique heading and returned all 288 values correctly. The test uses stable row keys and a single header row without merged cells.</p>
<p><a href="${link}/columns.py">Inspect the column test</a></p></section>`;
}

function departures({ runs }, link) {
  const rows = [false, true]
    .map((witness) => {
      const values = ["0.3.0", "0.4.0", "0.5.0"].map((version) => {
        const { counts } = runs[`spider ${version}`].find(
          (run) => run.threshold === 75 && run.witness === witness
        );
        if (
          counts.wrong ||
          counts.rejected !== 6 ||
          counts.correct + counts.withheld !== 12
        ) {
          throw new Error("Review the platform results");
        }
        return `<td>${counts.correct}/12</td>`;
      });
      return `<tr><th scope="row">${witness ? "With witness" : "No witness"}</th>${values.join("")}</tr>`;
    })
    .join("");
  return `<section><h2>Platform changes</h2>
<p>Of 18 synthetic rail pages, 12 have a valid platform. A witness is a second selector that must independently identify a replacement. Requiring a witness increased the number of valid updates left for review in Spider 0.5 from one to four.</p>
<table><thead><tr><th>Correct</th><th>0.3</th><th>0.4</th><th>0.5</th></tr></thead><tbody>${rows}</tbody></table>
<p>All runs used <code>--recover-at 75</code>. Each rejected all six invalid or ambiguous cases and returned no wrong platforms. We held these pages back during development of 0.4 and reused them as regression tests for 0.5.</p>
<p><a href="${link}/real_spider/departures.md">Review the rail cases</a></p></section>`;
}

export async function writeReport(repo, report, esc) {
  const [
    style,
    events,
    tls,
    workers,
    quality,
    speed,
    revised,
    revisedSpeed,
    passages,
    reviewedPassages,
    table,
    rail,
  ] = await Promise.all([
    read("report.css"),
    read("../benchmarks/real_spider/schedules.md"),
    benchmark("real_spider/results"),
    benchmark("throughput/results"),
    benchmark("articles/results"),
    benchmark("articles/throughput"),
    benchmark("articles/reviewed"),
    benchmark("articles/reviewed-throughput"),
    benchmark("snippets/results"),
    benchmark("snippets/reviewed"),
    benchmark("columns"),
    benchmark("departures"),
  ]);
  const https = tls.summary;
  const rates = workers.summary;
  const rows = [
    ["0.4 pooled", "https-pool"],
    ["0.3 pooled", "https-baseline-pool"],
    ["0.4 default", "https-current"],
    ["0.3 default", "https-baseline"],
    ["Scrapling", "https-scrapling"],
  ]
    .map(
      ([name, key]) =>
        `<tr><th scope="row">${name}</th><td>${https[key].cold_ms.toFixed(1)}</td><td>${https[key].connections}</td></tr>`
    )
    .join("");
  const link = `${repo}/tree/v0.5.0/benchmarks`;
  const previous = `${repo}/tree/v0.4.0/benchmarks`;
  const html = `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>Blood Spider 0.12 · Accuracy and speed</title>
<style>${style}</style></head>
<body><article><header><span>Blood Spider</span><span>v0.25.0</span></header>
<h1>How much of an article does Spider keep?</h1>
${await qualityOverview(repo)}
${articles(quality, link, esc)}
${review(quality, revised, link)}
${snippets(passages)}
${reviewedSnippets(reviewedPassages, link)}
${articleSpeed(speed, revisedSpeed)}
${columns(table, link)}
${departures(rail, link)}
<section id="history"><h2>Schedule changes in 0.4</h2>
<p>One page moved the CSS class for a 09:20 talk to its 10:20 end time. Spider 0.4 followed the original label and marker to get 09:20. Spider 0.3 withheld the time for review.</p>
<p>Every page has one correct start. Green shows correct times, red shows wrong times, and gray shows missing values.</p>
${schedules(events, esc)}
<p>Both Spider versions used a saved baseline and <code>--recover-at 75</code>. Scrapling 0.5.4 used the first CSS match, with and without adaptive relocation. All six wrong times came from selectors that still matched. A custom validator could change these results.</p>
<p>On separate fixtures, Spider 0.4 returned all 96 catalog values correctly, up from 87 in 0.3. Both versions got 10 of 13 prices right.</p>
<p><a href="${previous}/real_spider/schedules.md">See every returned timestamp</a></p></section>
<section><h2>Worker throughput in 0.4</h2>
<p>Across 20 local batches of 128 seeds, reusing a process raised median throughput from ${rates["one-shot-1"].seeds_per_s} to ${rates["persistent-1"].seeds_per_s} seeds/s with one slot. With four slots, it rose from ${rates["one-shot-4"].seeds_per_s} to ${rates["persistent-4"].seeds_per_s} seeds/s. Persistent workers finished sooner in 11 of 20 four-slot rounds.</p>
<p>Four persistent slots reached a sampled peak of 40.2 MiB in a separate 2,048-seed run. The sampler missed many short-lived processes. Measure memory on your own jobs before choosing a worker count.</p>
<p><a href="${previous}/throughput">See the memory traces</a></p></section>
<section><h2>HTTPS crawl in 0.4</h2><p>The test checked 26 requests, 720 titles, and their source URLs in order. Each median covers 11 fresh processes, including startup, output, and exit.</p>
<table><thead><tr><th>Client</th><th>Time (ms)</th><th>Sockets</th></tr></thead><tbody>${rows}</tbody></table>
<p>On Linux and macOS, the optional libcurl helper reuses a connection across requests. The default launches curl each time. The Scrapling run includes Python imports and scheduler waits.</p></section>
<section><h2>1,000 titles in 0.4</h2><p>Warm median time in milliseconds to parse the same saved HTML and extract all 1,000 titles. Shorter bars mean less time.</p>
${timings(report, esc)}
<p class="small">One shared Linux host, local fixtures and no browser rendering. These tests do not predict accuracy or speed on a different site.</p></section>
<footer><a href="${repo}/releases/tag/v0.25.0">Download v0.25.0</a><a href="${repo}/tree/v0.25.0/benchmarks">Reproduce the tests</a></footer>
</article></body></html>`;
  await writeFile("dist/report.html", html);
}
