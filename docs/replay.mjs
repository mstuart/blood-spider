import { readFile } from "node:fs/promises";

const load = async (name) =>
  JSON.parse(await readFile(`../benchmarks/${name}.json`, "utf8"));

function article(label, score) {
  return `<tr><th scope="row">${label}</th><td>${score.f1.toFixed(4)}</td><td>${score.recall.toFixed(4)}</td><td>${score.exact}</td><td>${score.empty}</td></tr>`;
}

const tasks = [
  ["schema", "Schema"],
  ["strict", "Strict"],
  ["recover", "Recovery"],
  ["sparse", "3 of 750 keys"],
];

async function firstComparison(repo) {
  const { readers, ids, bootstrap } = await load("prospective/results");
  const { summary } = await load("prospective/development");
  const revised = summary.scores;
  if (
    summary.improved.length !== 10 ||
    summary.worse.length ||
    summary.tied.length ||
    revised.empty ||
    revised.without_rate <= readers.candidate.scores.without_rate
  ) {
    throw new Error("Review the revised article scores");
  }
  const interval = bootstrap.word_f1_differences.trafilatura;
  if (
    ids.length !== 295 ||
    bootstrap.domains !== 291 ||
    interval.low >= 0 ||
    interval.high <= 0 ||
    JSON.stringify(readers.candidate.rows) !==
      JSON.stringify(readers.previous.rows)
  ) {
    throw new Error("Review the reserved article comparison");
  }
  const row = (label, reader) => {
    const s = reader.scores;
    return `<tr><th scope="row">${label}</th><td>${s.word.f1.toFixed(4)}</td><td>${s.exact}</td><td>${s.empty}</td></tr>`;
  };
  return `<section id="first-295" aria-label="First run on 295 articles">
<h2>How well did Spider read unfamiliar sites?</h2>
<p>Trafilatura scored higher on mean word F1 across 295 reserved articles from 291 domains. Spider matched more articles exactly and returned six empty results. Both releases of Spider returned identical text and statuses on every page.</p>
<table class="spider-runs" aria-label="Mean scores on 295 reserved articles"><thead><tr><th scope="col">Reader</th><th scope="col">Word F1</th><th scope="col">Exact</th><th scope="col">Empty</th></tr></thead><tbody>
${row("Spider 0.22", readers.candidate)}
${row("Spider 0.21", readers.previous)}
${row("Trafilatura 2.4", readers.trafilatura)}
</tbody></table>
<p>We fixed the reader builds and scoring rules before the first run. The 95% paired interval for Spider minus Trafilatura runs from ${interval.low.toFixed(4)} to +${interval.high.toFixed(4)}. It includes zero, so this sample leaves the ranking on other domains uncertain.</p>
<p><a href="${repo}/blob/main/benchmarks/prospective/RESULTS.md">Check the first results and the preregistered protocol</a></p></section>
<section id="revised-295" aria-label="Development results on 295 known articles">
<h2>What changed after we reviewed the misses?</h2>
<p>Spider 0.23 recovered six empty articles and improved four partial results. The other ${ids.length - summary.improved.length} outputs stayed the same. Mean word F1 reached ${revised.word.f1.toFixed(4)}. We used these pages during development, so the change measures progress on known articles.</p>
<p>The reader included more unwanted snippets, up from ${(100 * readers.candidate.scores.without_rate).toFixed(2)}% to ${(100 * revised.without_rate).toFixed(2)}%. Check where each story starts and ends before using the text.</p>
<p><a href="${repo}/blob/main/benchmarks/prospective/DEVELOPMENT.md">Compare the ten changed articles</a></p></section>`;
}

async function refinements(repo) {
  const [reader, times] = await Promise.all([
    load("webmain/refinement"),
    load("window_tail/results"),
  ]);
  const { main, main_large: large } = reader.scores;
  const { window: spider, peer } = times.runs["https/sparse"].summary;
  if (
    reader.version !== "spider 0.26.0" ||
    main.changed !== 5 ||
    main.worse ||
    large.errors ||
    times.runs["https/sparse"].samples.length !== 18
  ) {
    throw new Error("Check the revised filter and uneven response times");
  }
  const row = (name, value) =>
    `<tr><th scope="row">${name}</th><td>${value.elapsed_ms.toFixed(2)}</td><td>${value.service_span_ms.toFixed(2)}</td></tr>`;
  return `<section id="deep-pages" aria-label="Spider 0.26 development results">
<h2>What happened to deeply nested pages?</h2>
<p>On the same 176 development pages, Spider 0.26 recovered two documents with deeply nested formatting. Three other changes kept a bibliography, isolated a story and removed a product grid from a description. The other 171 filtered results stayed the same.</p>
<p>Word F1 reached ${main.f1.toFixed(4)} with <code>--main</code>. One file exceeded 2 MiB. With <code>--large-file</code> too, Spider returned Markdown for every page and scored ${large.f1.toFixed(4)}. Trafilatura scored 0.8532 on these pages.</p>
<p><a href="${repo}/blob/main/benchmarks/webmain/REFINEMENT.md">Check the five changed outputs</a></p></section>
<section id="slow-pages" aria-label="Six rounds with uneven delays">
<h2>What does one slow response cost?</h2>
<p>On a local HTTPS server, 4 of 64 pages took 99 ms each. The rest took 3 ms. Both clients used four connections. Median times below are in milliseconds.</p>
<table class="spider-runs" aria-label="Elapsed and service times in milliseconds"><thead><tr><th scope="col">Client</th><th scope="col">Command</th><th scope="col">Service</th></tr></thead><tbody>
${row("Spider 0.25 prototype", spider)}
${row("aiohttp and lxml", peer)}
</tbody></table>
<p>The command time includes starting the process. The service time starts when the server receives the first child request and ends when the last response is ready. Spider finished the command sooner. The Python client kept connections working across the 16-page boundary and finished the service phase sooner.</p>
<p><a href="${repo}/tree/main/benchmarks/window_tail">Review the 72 HTTP and HTTPS trials</a></p></section>`;
}

async function mixedPages(repo) {
  const [baseline, followup] = await Promise.all([
    load("webmain/results"),
    load("webmain/development"),
  ]);
  const first = baseline.scores;
  const later = followup.scores;
  const pages = Object.keys(baseline.rows).length;
  if (
    pages !== 176 ||
    followup.version !== "spider 0.25.0" ||
    later.markdown.changed ||
    later.main.f1 <= first.markdown.f1
  ) {
    throw new Error("Review the mixed page comparison");
  }
  const row = (name, score) =>
    `<tr><th scope="row">${name}</th><td>${score.f1.toFixed(4)}</td><td>${score.four.toFixed(4)}</td><td>${score.errors}</td></tr>`;
  const labels = `<thead><tr><th scope="col">Reader</th><th scope="col">Word F1</th><th scope="col">4-token F1</th><th scope="col">Errors</th></tr></thead>`;
  return `<section id="mixed-first" aria-label="First run on mixed pages">
<h2>How much of the page should you keep?</h2>
<p>We measured text overlap on ${pages} mixed pages from 158 sites. Trafilatura led on both tasks. For articles, the paired interval includes zero. For Markdown, Spider kept more navigation and sidebars, and the gap was larger.</p>
<table class="spider-runs" aria-label="First scores on mixed pages">${labels}<tbody>
${row("Spider 0.23 article", first.article)}
${row("Trafilatura 2.4 text", first.text)}
${row("Spider 0.23 Markdown", first.markdown)}
${row("Trafilatura 2.4 Markdown", first.trafilatura_md)}
</tbody></table>
<p><a href="${repo}/blob/main/benchmarks/webmain/RESULTS.md">Read the first measurements and uncertainty intervals</a></p></section>
<section id="mixed-later" aria-label="Development on the same mixed pages">
<h2>When to use the main content filter</h2>
<p>Use <code>markdown --main</code> to remove common menus and footers. On the same pages, word F1 rose on ${later.main.better} and fell on ${later.main.worse} compared with the full conversion. Keep the default when navigation or sidebars hold useful links.</p>
<table class="spider-runs" aria-label="Spider 0.25 development scores">${labels}<tbody>
${row("Article", later.article)}
${row("Markdown", later.markdown)}
${row("Main content", later.main)}
${row("Main, larger file", later.main_large)}
</tbody></table>
<p>We used these pages during development. Another 212 pages remain reserved. The larger input limit applies to one saved file. Neither score tests whether a code block still runs or whether the columns in a table line up.</p>
<p><a href="${repo}/blob/main/benchmarks/webmain/DEVELOPMENT.md">Check each mode and replay the comparison</a></p></section>`;
}

async function fieldsAndWindows(repo) {
  const [comparison, windows] = await Promise.all([
    load("attributes/comparison"),
    load("poolstore/windows"),
  ]);
  const times = windows.timing.summary;
  const { before, after } = comparison;
  if (
    after.version !== "spider 0.24.0" ||
    after.paths.css.wrong ||
    after.attributes.css.wrong ||
    after.attributes.xpath.wrong ||
    windows.timing.rows.length !== 50
  ) {
    throw new Error("Check the attribute and window comparisons");
  }
  return `<section id="attribute-coverage" aria-label="HTML link parameters and positional selectors">
<h2>Did the link survive extraction?</h2>
<p>The URL <code>/a?x=1&amp;region=US</code> contains a parameter named <code>region</code>. Spider 0.23 read its first three letters as part of an HTML entity. Spider 0.24 keeps the complete parameter.</p>
<p>Both CSS and XPath matched lxml on ${after.attributes.css.matched.toLocaleString("en-US")} attribute values each. Both missed ${before.attributes.css.wrong} in 0.23. The two projections share the same parser. Generated CSS paths found only their original element in ${after.paths.css.matched} of 39 cases, up from ${before.paths.css.matched}.</p>
<p><a href="${repo}/tree/main/benchmarks/attributes">Check attribute decoding and selector reuse</a></p></section>
<section id="small-windows" aria-label="HTTPS transport trials">
<h2>How much does the transfer method matter?</h2>
<p>With four jobs and four pages per window, median time fell from ${times.before4.ms.toFixed(2)} to ${times.after4.ms.toFixed(2)} ms. Memory use at that window size barely changed. The aiohttp and lxml client took ${times.peer.ms.toFixed(2)} ms.</p>
<p>The test used 129 pages on a local HTTPS server. Both Spider builds used the same Linux helper. Only the prototype could use the memory-backed file for a four-page window. The feature is opt-in. Connections to remote sites can spend more time waiting for the server.</p>
<p><a href="${repo}/tree/main/benchmarks/poolstore">Review all 66 timing and memory trials</a></p></section>`;
}

export async function replay(repo) {
  const [body, prior, original, timing] = await Promise.all([
    load("unseen/body"),
    load("unseen/layouts"),
    load("unseen/holdout"),
    load("indexing/results"),
  ]);
  if (
    body.executable.sha256 !== timing.binaries["0.22.0"] ||
    original.pages !== 292 ||
    body.scores.holdout.errors ||
    Object.keys(body.changes.holdout).length !== 23 ||
    Object.keys(body.changes.dev).length ||
    timing.rows.length !== 36
  ) {
    throw new Error("Verify the 0.22 reader and extraction measurements");
  }
  const times = tasks.map(([name, label]) => {
    const row = timing.summary[name];
    const ms = (key) => (row.median_ns[key] / 1e6).toFixed(2);
    return `<tr><th scope="row">${label}</th><td>${ms("0.21.0")}</td><td>${ms("0.22.0")}</td><td>${row.wins}/36</td></tr>`;
  });
  return `${await refinements(repo)}${await mixedPages(repo)}${await fieldsAndWindows(repo)}${await firstComparison(repo)}<section id="body-replay" aria-label="Reader replay on known articles">
<h2>What happened to the 23 missing articles?</h2>
<p>Spider 0.22 recovered all 23 on two sites. A sharing panel hid 13 articles. A malformed browser conditional hid the start of the other ten. The table shows all 292 evaluation pages. The remaining 269 pages and the 200 development outputs stayed the same.</p>
<table class="spider-runs" aria-label="Dragnet article replay"><thead><tr><th scope="col">Reader</th><th scope="col">F1</th><th scope="col">Recall</th><th scope="col">Exact</th><th scope="col">Empty</th></tr></thead><tbody>
${article("Spider 0.22", body.scores.holdout)}
${article("Spider 0.21", prior.scores.holdout)}
${article("Trafilatura 2.4", original.readers.trafilatura.scores)}
</tbody></table>
<p>Trafilatura still had higher recall. These scores compare sequences of four tokens. We used these pages during development, so this result cannot predict a winner on new sites.</p>
<p><a href="${repo}/blob/main/benchmarks/unseen/body.md">Replay all 492 pages</a></p></section>
<section id="baseline-index" aria-label="Warm extraction sessions">
<h2>Does indexing the baseline save time?</h2>
<p>Each row shows median milliseconds for 32 saved pages. A win means 0.22 finished before 0.21 in the same round. Each version used the same Python client with open sessions.</p>
<table class="spider-runs" aria-label="Repeated requests in Python"><thead><tr><th scope="col">Workload</th><th scope="col">0.21</th><th scope="col">0.22</th><th scope="col">Wins</th></tr></thead><tbody>${times.join("")}</tbody></table>
<p>The last workload supplies three keys per page from a saved layout of 750 rows. The other three use grouped prices and accessible names. The custom lxml reader took ${(timing.summary.recover.median_ns.lxml / 1e6).toFixed(2)} ms on the recovery task.</p>
<p><a href="${repo}/tree/main/benchmarks/indexing">Reproduce the sessions and check the answers</a></p></section>`;
}
