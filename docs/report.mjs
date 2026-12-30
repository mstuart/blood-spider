import { readFile, writeFile } from "node:fs/promises";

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

export async function writeReport(repo, report, esc) {
  const [style, events, tls, workers] = await Promise.all([
    read("report.css"),
    read("../benchmarks/real_spider/schedules.md"),
    read("../benchmarks/real_spider/results.json"),
    read("../benchmarks/throughput/results.json"),
  ]);
  const https = JSON.parse(tls).summary;
  const rates = JSON.parse(workers).summary;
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
  const link = `${repo}/tree/v0.4.0/benchmarks`;
  const html = `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>Blood Spider 0.4 · Accuracy and speed</title>
<style>${style}</style></head>
<body><article><header><span>Blood Spider</span><span>v0.4.0</span></header>
<h1>How often does Spider get it right?</h1>
<p>A conference moved a CSS class from the start of a talk to its end. The old selector still worked. It would have sent attendees to a 09:20 talk at 10:20.</p>
<p>Spider 0.3 held that update for review. Version 0.4 found 09:20 by following the original label and marker. Across 16 changes it returned 12 correct times, up from four. Four still need review.</p>
<p><a href="${repo}/releases/tag/v0.4.0">Download release</a> · <a href="${link}">Reproduce the tests</a></p>
<section><h2>Sixteen schedule changes</h2>
<p>Every page has one correct start. Green shows correct times, red shows wrong times and gray shows missing values.</p>
${schedules(events, esc)}
<p>Both Spider versions used a saved baseline and <code>--recover-at 75</code>. Scrapling 0.5.4 used the first CSS match, with and without adaptive relocation. All six wrong times came from selectors that still matched. A custom validator could change these results.</p>
<p><a href="${link}/real_spider/schedules.md">See every returned timestamp</a></p></section>
<section><h2>A test the matcher hadn’t seen</h2>
<p>We used the schedule, price and catalog pages during development. We kept 18 rail departure pages separate until the matching rules were frozen. Twelve have a valid platform and six should stay empty.</p>
<table><thead><tr><th>Correct answers</th><th>0.3</th><th>0.4</th></tr></thead><tbody>
<tr><th>Rail</th><td>4/12</td><td>9/12</td></tr><tr><th>Rail with witness</th><td>4/12</td><td>5/12</td></tr>
<tr><th>Catalog</th><td>87/96</td><td>96/96</td></tr><tr><th>Prices</th><td>10/13</td><td>10/13</td></tr></tbody></table>
<p>Neither version returned a wrong value in these runs. Both rejected all six invalid rail cases. A witness is a second selector that must identify a replacement independently. When a hidden copy kept the same marker as the live platform, the witness matched twice and Spider withheld the value.</p>
<p><a href="${link}/real_spider/departures.md">Review the rail cases</a></p></section>
<section><h2>When to keep workers alive</h2>
<p>Across 20 local batches of 128 seeds, reusing a process raised median throughput from ${rates["one-shot-1"].seeds_per_s} to ${rates["persistent-1"].seeds_per_s} seeds/s with one slot. With four slots, it rose from ${rates["one-shot-4"].seeds_per_s} to ${rates["persistent-4"].seeds_per_s} seeds/s. Persistent workers finished sooner in 11 of 20 four-slot rounds.</p>
<p>Four persistent slots reached a sampled peak of 40.2 MiB in a separate 2,048-seed run. The sampler missed many short-lived processes. Measure memory on your own jobs before choosing a worker count.</p>
<p><a href="${link}/throughput">See the memory traces</a></p></section>
<section><h2>What one HTTPS crawl costs</h2><p>The harness checked 26 requests, 720 titles and their source URLs in order. Each median covers 11 fresh processes, including startup, output and exit.</p>
<table><thead><tr><th>Client</th><th>Time (ms)</th><th>Sockets</th></tr></thead><tbody>${rows}</tbody></table>
<p>On Linux and macOS, the optional libcurl helper reuses a connection across requests. The default launches curl each time. The Scrapling run includes Python imports and scheduler waits.</p></section>
<section><h2>One thousand titles</h2><p>Warm median time in milliseconds to parse the same saved HTML and extract all 1,000 titles. Shorter bars mean less time.</p>
${timings(report, esc)}
<p class="small">One shared Linux host, local fixtures and no browser rendering. These tests do not predict accuracy or speed on a different site.</p></section>
</article></body></html>`;
  await writeFile("dist/report.html", html);
}
