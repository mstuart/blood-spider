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

async function scheduling(repo) {
  const report = await load("scheduling/results");
  const timings = [];
  const resources = [];
  for (const [key, name] of [
    ["small", "960 small"],
    ["medium", "256 medium"],
    ["uniform", "64 equal delays"],
    ["sparse", "64 with 4 slow"],
  ]) {
    const { summary, rows } = report.groups[key];
    if (report.version !== "spider 0.33.0" || rows.length !== 32) {
      throw new Error("Verify the four HTTP schedules");
    }
    const a = summary.plain_fixed;
    const b = summary.plain_rolling;
    timings.push(
      `<tr><th scope="row">${name}</th><td>${a.elapsed_ms.toFixed(1)}</td><td>${b.elapsed_ms.toFixed(1)}</td><td>${summary.plain_rolling_faster}/8</td></tr>`
    );
    resources.push(
      `<tr><th scope="row">${name}</th><td>${a.child_ms.toFixed(1)} / ${b.child_ms.toFixed(1)}</td><td>${a.cpu_ms.toFixed(1)} / ${b.cpu_ms.toFixed(1)}</td></tr>`
    );
  }
  return `<section id="rolling-delays" aria-label="HTTP delays and scheduling">
<h2>When does rolling HTTP finish sooner?</h2>
<p>Try rolling when a few responses are much slower than the rest. With four slow pages, rolling won all eight pairs. Fixed windows finished sooner on most crawls without added delays.</p>
<table class="spider-runs" aria-label="Median crawl time in milliseconds"><thead><tr><th scope="col">Children</th><th scope="col">Fixed ms</th><th scope="col">Rolling ms</th><th scope="col">Rolling wins</th></tr></thead><tbody>${timings.join("")}</tbody></table>
<p>The local server returned 8 kB per small page and 512 kB per medium page. Both 64-page runs used 8 kB responses and the same total delay. One delayed each response by 9 ms. The other delayed four by 99 ms each and the rest by 3 ms each.</p>
<details><summary>Compare time to the first child and CPU cost</summary>
<p>Each pair shows fixed / rolling in milliseconds. Rolling delivered the first child earlier in both delayed tests. It used more CPU in all four.</p>
<table class="spider-runs" aria-label="First child and CPU time in milliseconds"><thead><tr><th scope="col">Children</th><th scope="col">First child</th><th scope="col">CPU</th></tr></thead><tbody>${resources.join("")}</tbody></table></details>
<p>These medians cover 64 runs of Spider 0.33 with memory sampling off. <a href="${repo}/blob/main/benchmarks/scheduling/RESULTS.md">Compare 64 more runs with sampling on</a> and check the request counts.</p></section>`;
}

async function rollingTrial(repo) {
  const rows = [];
  const reports = await Promise.all(
    ["refill", "repeat", "third"].map((name) => load(`rolling_buffer/${name}`))
  );
  for (const [index, report] of reports.entries()) {
    for (const [key, label] of [
      ["small", "8 kB"],
      ["medium", "512 kB"],
    ]) {
      const { summary, rows: trials } = report.groups[key];
      if (trials.length !== 36 || report.versions.after !== "spider 0.33.0") {
        throw new Error("Check the HTTP refill trials");
      }
      const ms = (mode) => summary[mode].elapsed_ms.toFixed(1);
      rows.push(
        `<tr><th scope="row">${index + 1} · ${label}</th><td>${ms("before_rolling")}</td><td>${ms("after_rolling")}</td><td>${ms("after_fixed")}</td></tr>`
      );
    }
  }
  return `<section id="early-refill" aria-label="Rolling HTTP prototype">
<h2>Should Spider start a request before writing the next row?</h2>
<p>We tried starting one more request while Spider processed a successful response. It beat the earlier schedule in 35 of 72 pairs. For 512 kB pages, median peak memory rose in all three sets. We left the change out of 0.33.</p>
<p>Each cell shows the median time in milliseconds for 12 crawls without added delay. We used 960 small pages or 256 larger ones after the index. The fixed window was fastest on all six medians.</p>
<table class="spider-runs" aria-label="Rolling HTTP elapsed milliseconds"><thead><tr><th scope="col">Set and size</th><th scope="col">0.32 rolling</th><th scope="col">Trial rolling</th><th scope="col">Trial fixed</th></tr></thead><tbody>${rows.join("")}</tbody></table>
<p><a href="${repo}/blob/main/benchmarks/sustained/COMPARE.md">Review all 504 crawls, including the HTTPS comparison with aiohttp and lxml</a></p></section>`;
}

async function peakMemory(repo) {
  const { groups } = await load("refill_memory/incremental");
  const mb = (run) => (run.tree_pss_kib / 1024).toFixed(1);
  const row = ([key, children]) => {
    const { rows, summary } = groups[`${key}/https`];
    if (
      rows.length !== 18 ||
      rows.some((sample) => sample.complete_samples < 1)
    ) {
      throw new Error("Check the HTTPS memory samples");
    }
    return `<tr><th scope="row">${children}</th><td>${mb(summary.window64)}</td><td>${mb(summary.incremental)}</td><td>${mb(summary.peer)}</td></tr>`;
  };
  return `<section id="https-memory" aria-label="Memory on HTTPS">
<h2>How much memory did a 64-page window use?</h2>
<p>Spider 0.28 can release pages as it reads them from its HTTPS helper. We measured the CLI and helper together on Linux, with four jobs and no added delay. The Python client used aiohttp and lxml and wrote smaller records in completion order.</p>
<table class="spider-runs"><caption>Median peak sampled memory in MiB, six trials per setting</caption><thead><tr><th scope="col">Child pages</th><th scope="col">Buffered</th><th scope="col">Rolling</th><th scope="col">Python</th></tr></thead><tbody>${[
    ["small", "960 at 8 kB"],
    ["medium", "256 at 512 kB"],
  ]
    .map(row)
    .join("")}</tbody></table>
<p>Proportional set size splits shared memory among processes. Sampling can miss short peaks. Check the <a href="${repo}/blob/main/benchmarks/refill_memory/INCREMENTAL.md">elapsed times and all 36 trials</a> before choosing a mode.</p></section>`;
}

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

async function markdownStructure(repo) {
  const { scores, builds } = await load("markdown/results");
  if (
    builds.spider_1.version !== "spider 0.28.0" ||
    builds.spider_2.version !== "spider 0.29.0"
  ) {
    throw new Error("Check the Markdown builds");
  }
  const converters = [
    ["spider_2", "Spider 0.29"],
    ["spider_1", "Spider 0.28"],
    ["pandoc", "Pandoc"],
    ["markdownify", "Markdownify"],
    ["markdownify_callback", "With language callback"],
    ["html2text", "html2text"],
  ];
  const row = ([key, label]) => {
    const saved = scores[key].passed;
    return `<tr><th scope="row">${label}</th><td>${saved.code}</td><td>${saved.languages}</td><td>${saved.headings}</td><td>${saved.links}</td><td>${saved.tables}</td></tr>`;
  };
  return `<section id="markdown-structure" aria-label="Markdown round trips">
<h2>What survived a Markdown conversion?</h2>
<p>We converted 12 short HTML examples, parsed the Markdown with markdown-it-py and compared the results with the original HTML. Each column counts examples that kept every item in that category. We used these examples to fix the writer. They cannot predict performance on unfamiliar sites.</p>
<table class="spider-runs" aria-label="Matches out of 12"><thead><tr><th scope="col">Converter</th><th scope="col">Code</th><th scope="col">Language</th><th scope="col">Headings</th><th scope="col">Links</th><th scope="col">Tables</th></tr></thead><tbody>${converters.map(row).join("")}</tbody></table>
<p>A server can treat literal parentheses and their encoded forms as different paths. We counted an exact link only when the destination, title and label survived. <a href="${repo}/tree/main/benchmarks/markdown">Inspect the examples and outputs</a>.</p></section>`;
}

async function newsReplay(repo) {
  const {
    current,
    baseline,
    words_vs_baseline: changes,
    version,
  } = await load("daniel/development");
  const previews = await load("daniel/previews");
  const lists = await load("webmain/listings32");
  const older = await load("webmain/listings31");
  if (
    version !== "spider 0.32.0" ||
    previews.version !== "spider 0.35.0" ||
    changes.higher + changes.lower + changes.tied !== 1171 ||
    lists.scores.later_filtered.pages !== 212
  ) {
    throw new Error("Review the development replay");
  }
  const row = (label, group) =>
    `<tr><th scope="row">${label}</th><td>${group.word.by_site.toFixed(4)}</td><td>${group.four.by_site.toFixed(4)}</td><td>${group.statuses.empty}</td></tr>`;
  return `<section id="news-replay" aria-label="Changes on known news sites">
<h2>Did Spider recover the missing articles?</h2>
<p>We used these pages during development. Comparing 0.32 with 0.28 on 1,171 articles, ${changes.higher} scored higher on word F1 and ${changes.lower} scored lower. The table gives each site equal weight. Four-token F1 measures overlap in sequences of four consecutive tokens.</p>
<table class="spider-runs" aria-label="News extraction during development"><thead><tr><th scope="col">Reader</th><th scope="col">Word F1</th><th scope="col">Four-token F1</th><th scope="col">Empty</th></tr></thead><tbody>
${row("Spider 0.28", baseline)}
${row("Spider 0.32", current)}
${row("Spider 0.35", previews.current)}
</tbody></table>
<p>Spider 0.32 <a href="${repo}/blob/main/benchmarks/daniel/DEVELOPMENT.md">recovered six missing articles</a>. The 0.35 preview filter improved word F1 on 23 more pages, all from two Russian-language sites. It dropped 16,071 unmatched tokens and 94 matches. <a href="${repo}/blob/main/benchmarks/daniel/PREVIEWS.md">Check the precision and recall tradeoff</a>.</p>
<p>For archives with several posts, we tested the collection reader separately. With form controls filtered out, mean word F1 on 212 known mixed pages rose from ${older.scores.later_filtered.word.toFixed(4)} to ${lists.scores.later_filtered.word.toFixed(4)}. Each page has equal weight here.</p>
<p><a href="${repo}/blob/main/benchmarks/webmain/LISTINGS.md">Compare both collection modes on all 388 pages</a></p></section>`;
}

async function mixedCrawls(repo) {
  const { groups, config } = await load("mixed_rolling/results");
  const { summary } = await load("mixed_rolling/reuse");
  const rows = [];
  for (const scheme of ["http", "https"]) {
    for (const jobs of [4, 16]) {
      const group = groups[`mixed/${scheme}/${jobs}`];
      if (group.rows.length !== config.rounds * 4) {
        throw new Error("Check the mixed crawl trial count");
      }
      const results = group.summary;
      for (const schedule of config.cases[scheme]) {
        const sample = results[schedule];
        const pair = results.ratios[`${schedule}_over_peer`]?.active_pps;
        const wins = pair ? `${pair.faster}/${config.rounds}` : "—";
        rows.push(
          `<tr><th scope="row">${scheme.toUpperCase()} × ${jobs}</th><td>${schedule === "peer" ? "Python" : schedule}</td><td>${sample.pps.toFixed(0)}</td><td>${sample.active_pps.toFixed(0)}</td><td>${wins}</td></tr>`
        );
      }
    }
  }
  const fixed = summary.fixed16.after_over_before;
  return `<section id="mixed-crawls" aria-label="Local crawl comparison">
<h2>Does a larger request window help?</h2>
<p>Compare Spider with aiohttp and lxml on the same 1,000 local pages. Each run had to return every expected URL and heading. The server delayed 43 replies. Each row shows the median pages per second over eight runs. The full rate includes startup. The active rate starts with the robots request and includes shutdown.</p>
<table class="spider-runs" aria-label="Mixed crawl speeds"><thead><tr><th scope="col">Protocol × jobs</th><th scope="col">Client</th><th scope="col">Full</th><th scope="col">Active</th><th scope="col">Active wins vs. Python</th></tr></thead><tbody>${rows.join("")}</tbody></table>
<p>The number after a schedule is the window size. With <code>private16</code>, each HTTP worker can reuse its own connection. On HTTPS, compare <code>rolling64</code> with <code>fixed64</code> to isolate the effect of processing replies as they arrive.</p>
<p>In a <a href="${repo}/blob/main/benchmarks/mixed_rolling/POOL.md">separate comparison of HTTPS helpers</a>, retaining up to 16 connections improved the full rate by ${((fixed.pps - 1) * 100).toFixed(1)}% at 16 jobs with a fixed window of 16. This is a paired result on one host. <a href="${repo}/blob/main/benchmarks/mixed_rolling/RESULTS.md">Inspect the paired rates and limits</a> before choosing a schedule.</p></section>`;
}

async function storyBodies(repo) {
  const [recent, first, older] = await Promise.all([
    load("publishers/layouts40"),
    load("publishers/results"),
    load("daniel/layouts40"),
  ]);
  if (
    Object.keys(recent.rows).length !== 191 ||
    Object.keys(older.rows).length !== 1171
  ) {
    throw new Error("Check both prose samples");
  }
  const old = older.summary.readers;
  const rows = [
    [
      "191 articles",
      recent.summary.markdown,
      first.summary.readers.trafilatura,
    ],
    ["1,171 articles", old.text, old.trafilatura],
  ].map(
    ([label, prose, other]) =>
      `<tr><th scope="row">${label}</th><td>${prose.site_f1.toFixed(4)}</td><td>${other.site_f1.toFixed(4)}</td></tr>`
  );
  const delta =
    recent.summary.markdown.paired.candidate_minus_trafilatura_markdown;
  return `<section id="story-bodies" aria-label="Prose development results">
<h2>Which reader should I use for a story?</h2>
<p>For a story without the headline, try <code>prose</code>. Check the lead and last paragraph on several sites first. Both samples below were used during development. The table shows word F1 averaged by site, with empty results scored as zero.</p>
<table class="spider-runs" aria-label="Story body word F1 by site"><thead><tr><th scope="col">Sample</th><th scope="col">Spider 0.40 prose</th><th scope="col">Trafilatura 2.4</th></tr></thead><tbody>${rows.join("")}</tbody></table>
<p>On the <a href="${repo}/blob/main/benchmarks/publishers/PROSE.md">191 articles from 97 sites</a>, both readers returned Markdown. We compared the text after removing formatting. Spider scored higher on ${delta.better} pages, lower on ${delta.worse} and tied on ${delta.tied}.</p>
<p>On the <a href="${repo}/blob/main/benchmarks/daniel/LAYOUTS.md">older DAnIEL pages from 385 sites</a>, the comparison used plain text. Spider returned no body on ${old.text.statuses.empty} pages. Spider's earlier <code>article --text</code> reader scored ${old.article.site_f1.toFixed(4)} on that sample. Use it as a second check, especially on older sites.</p></section>`;
}

async function publishers(repo) {
  const { summary, rows } = await load("publishers/results");
  const { readers, paired } = summary;
  const gap = paired.candidate_minus_trafilatura;
  if (Object.keys(rows).length !== 191 || readers.candidate.sites !== 97) {
    throw new Error("Review the publisher sample");
  }
  const row = (label, name) => {
    const result = readers[name];
    return `<tr><th scope="row">${label}</th><td>${result.site_f1.toFixed(4)}</td><td>${result.site_four.toFixed(4)}</td><td>${result.page_f1.toFixed(4)}</td></tr>`;
  };
  const [lo, hi] = gap.paired95;
  return `<section id="publisher-articles" aria-label="First results on unfamiliar publishers">
<h2>How much extra text did the readers include?</h2>
<p>We compared main Markdown with the supplied text of 191 news articles on 97 unfamiliar sites. Spider 0.37 kept more reference words, but Trafilatura included less extra text. It led on word F1 on ${gap.worse} of the 191 articles.</p>
<table class="spider-runs" aria-label="Article text from 97 sites"><thead><tr><th scope="col">Reader</th><th scope="col">Word F1 by site</th><th scope="col">Four-token F1 by site</th><th scope="col">Word F1 by page</th></tr></thead><tbody>
${row("Spider 0.37", "candidate")}
${row("Spider 0.36", "previous")}
${row("Trafilatura 2.4", "trafilatura")}
</tbody></table>
<p>Our primary measure gave each site equal weight. The difference in word F1 for Spider 0.37 minus Trafilatura was ${gap.site_difference.toFixed(4)}. The paired 95% interval ran from ${lo.toFixed(4)} to ${hi.toFixed(4)}. All three readers returned text for every article.</p>
<p><a href="${repo}/blob/main/benchmarks/publishers/RESULTS.md">Review the comparison and the screening rules</a></p></section>`;
}

async function regions(repo) {
  const { summary, rows } = await load("regions/results");
  const { summary: layoutSummary } = await load("regions/references");
  const updated = layoutSummary.readers.candidate;
  const delta = layoutSummary.candidate_minus["spider_0.33.0"].word;
  const { readers, paired } = summary;
  if (Object.keys(rows).length !== 5593 || readers.candidate.sites !== 4611) {
    throw new Error("Review the WebMainBench region sample");
  }
  const row = (label, name) => {
    const result = readers[name];
    return `<tr><th scope="row">${label}</th><td>${result.site_f1.toFixed(4)}</td><td>${result.site_four.toFixed(4)}</td><td>${result.zero_tokens}</td></tr>`;
  };
  const gap = paired.candidate_minus_trafilatura;
  const [lo, hi] = gap.paired95;
  return `<section id="region-coverage" aria-label="First results on annotated HTML">
<h2>How much main text survived on 4,611 unfamiliar sites?</h2>
<p>Trafilatura led on text coverage. We compared Markdown with text from the regions that human reviewers selected on 5,593 WebMainBench pages. Each site gets equal weight. The first score counts words, the second counts sequences of four words. Both reward keeping relevant text and excluding unrelated material.</p>
<table class="spider-runs" aria-label="Site averages on annotated HTML"><thead><tr><th scope="col">Reader</th><th scope="col">Word F1</th><th scope="col">Four-token F1</th><th scope="col">Pages with no tokens</th></tr></thead><tbody>
${row("Spider 0.33", "candidate")}
${row("Spider 0.32", "previous")}
${row("Trafilatura 2.4", "trafilatura")}
</tbody></table>
<p>Spider 0.33 minus Trafilatura averaged ${gap.site_difference.toFixed(4)} on word F1. The paired 95% interval ran from ${lo.toFixed(4)} to ${hi.toFixed(4)}. Spider returned three errors and three empty results. The scorer counted all six as zero. These scores measure text coverage only. They say little about table layout, math or speed.</p>
<p><a href="${repo}/blob/main/benchmarks/regions/RESULTS.md">See the breakdown by language group, layout and difficulty</a></p>
<h3>What changed after reviewing those pages?</h3>
<p>On the same pages, Spider 0.38 scored ${updated.word.site_f1.toFixed(4)} on word F1 and ${updated.four.site_f1.toFixed(4)} on four-token F1. Word F1 rose on ${delta.better} pages, fell on ${delta.worse} and stayed the same on ${delta.tied}. We used these pages to improve the reader, so the scores describe familiar sites.</p>
<p><a href="${repo}/blob/main/benchmarks/regions/REFERENCES.md">Review the changes and lost matches</a></p></section>`;
}

async function historicalNews(repo) {
  const { summary, rows } = await load("daniel/results");
  const { readers, paired } = summary;
  if (Object.keys(rows).length !== 1171 || readers.candidate.sites !== 385) {
    throw new Error("Review the DAnIEL sample");
  }
  const row = (label, name) => {
    const result = readers[name];
    return `<tr><th scope="row">${label}</th><td>${result.site_f1.toFixed(4)}</td><td>${result.page_f1.toFixed(4)}</td><td>${result.statuses.empty}</td></tr>`;
  };
  const gap = paired.candidate_minus_trafilatura;
  const [lo, hi] = gap.paired95;
  return `<section id="historical-news" aria-label="First results on DAnIEL">
<h2>How well did Spider read older news sites?</h2>
<p>We ran three readers on 1,171 saved articles from 385 sites. The DAnIEL pages date from 2011 and 2012. We fixed the sample and the scoring method before running the readers. An empty result, error or timeout scored zero.</p>
<table class="spider-runs" aria-label="Word F1 on DAnIEL"><thead><tr><th scope="col">Reader</th><th scope="col">By site</th><th scope="col">By page</th><th scope="col">Empty</th></tr></thead><tbody>
${row("Spider 0.28", "candidate")}
${row("Spider 0.27", "previous")}
${row("Trafilatura 2.4", "trafilatura")}
</tbody></table>
<p>For the primary comparison, we averaged word F1 within each site and gave every site the same weight. Spider 0.28 minus Trafilatura was ${gap.site_difference.toFixed(4)}. The paired 95% interval ran from ${lo.toFixed(4)} to ${hi.toFixed(4)}. These historical pages tell us little about modern layouts.</p>
<p><a href="${repo}/blob/main/benchmarks/daniel/RESULTS.md">Check the protocol, language breakdown and verification notes</a></p></section>`;
}

async function development(repo) {
  const { scores, version } = await load("webmain/panels");
  if (
    version !== "spider 0.33.0" ||
    scores.later_md.pages !== 212 ||
    scores.initial_text.pages !== 176
  ) {
    throw new Error("Check the development comparison");
  }
  const row = (label, data) =>
    `<tr><th scope="row">${label}</th><td>${data.previous.toFixed(4)}</td><td>${data.current.toFixed(4)}</td><td>${data.trafilatura.toFixed(4)}</td></tr>`;
  return `<section id="known-pages" aria-label="Spider 0.33 on two known sets">
<h2>What changed on the 388 pages we reviewed?</h2>
<p>We used both groups during development. The table shows mean word F1. A blank or failed result counts as zero. Markdown keeps the main content. Text uses the article reader. Both allow larger saved files.</p>
<table class="spider-runs" aria-label="Mean word F1 on known mixed pages"><thead><tr><th scope="col">Pages and format</th><th scope="col">0.26</th><th scope="col">0.33</th><th scope="col">Trafilatura 2.4</th></tr></thead><tbody>
${row("176 Markdown", scores.initial_md)}
${row("212 Markdown", scores.later_md)}
${row("176 text", scores.initial_text)}
${row("212 text", scores.later_text)}
</tbody></table>
<p>Compared with 0.26 on the later 212 pages, ${scores.later_md.better} Markdown results improved and ${scores.later_md.worse} scored lower. The article reader returned ${scores.later_text.empty} empty results. Keep the original comparison below separate when estimating quality on other sites.</p>
<p><a href="${repo}/blob/main/benchmarks/webmain/PANELS.md">Review every changed score and replay both groups</a></p></section>`;
}

async function unfamiliar(repo) {
  const { rows, summary } = await load("webmain/prospective-results");
  const { readers, paired } = summary;
  const [lo, hi] = paired.candidate_md_minus_trafilatura_md.paired95;
  if (
    Object.keys(rows).length !== 212 ||
    hi >= 0 ||
    readers.candidate_text.statuses.empty !== 7
  ) {
    throw new Error("Review the first run on the 147 reserved sites");
  }
  const row = (label, name) => {
    const md = readers[`${name}_md`];
    const plain = readers[`${name}_text`];
    return `<tr><th scope="row">${label}</th><td>${md.f1.toFixed(4)}</td><td>${plain.f1.toFixed(4)}</td></tr>`;
  };
  return `<section id="unfamiliar" aria-label="First results on 212 mixed pages">
<h2>Did the filter work on other sites?</h2>
<p>Trafilatura scored higher on Markdown word F1 on 212 pages from 147 sites. We fixed the readers and scoring method before the first run. These sites were separate from the 176 pages we used to refine the filter.</p>
<table class="spider-runs" aria-label="Mean word F1 on reserved mixed pages"><thead><tr><th scope="col">Reader</th><th scope="col">Markdown</th><th scope="col">Plain text</th></tr></thead><tbody>
${row("Spider 0.26", "candidate")}
${row("Spider 0.25", "previous")}
${row("Trafilatura 2.4", "trafilatura")}
</tbody></table>
<p>Spider 0.26 recovered two failed Markdown conversions. One still failed, and the article reader returned seven empty results. The 95% paired interval for Spider 0.26 minus Trafilatura on Markdown runs from ${lo.toFixed(4)} to ${hi.toFixed(4)}. Word overlap measures text coverage. It cannot tell whether links, code and tables survived.</p>
<p><a href="${repo}/blob/main/benchmarks/webmain/PROSPECTIVE_RESULTS.md">Review the first run, status counts and paired intervals</a></p></section>`;
}

async function refills(repo) {
  const [http, https, sustained] = await Promise.all([
    load("window_tail/rolling"),
    load("window_tail/wider"),
    load("refill_memory/results"),
  ]);
  if (
    http.sha256.spider !== sustained.binaries.spider ||
    https.sha256.spider !== sustained.binaries.spider ||
    https.sha256["spider-pool"] !== sustained.binaries.pool ||
    sustained.rounds !== 6
  ) {
    throw new Error("Review the reader identity and trial counts");
  }
  const rows = [
    [http, "http", "rolling"],
    [https, "https", "window64"],
  ]
    .map(([data, protocol, mode]) => {
      const timing = data.runs[`${protocol}/sparse`].summary;
      const memory = sustained.groups[`medium/${protocol}`].summary;
      return [
        ["Window 16", "window16"],
        [mode === "rolling" ? "Rolling" : "Window 64", mode],
        ["Python", "peer"],
      ]
        .map(
          ([title, key]) =>
            `<tr><th scope="row">${protocol.toUpperCase()} ${title}</th><td>${timing[key].elapsed_ms.toFixed(2)}</td><td>${timing[key].service_span_ms.toFixed(2)}</td><td>${(memory[key].tree_pss_kib / 1024).toFixed(1)}</td></tr>`
        )
        .join("");
    })
    .join("");
  return `<section id="refills" aria-label="Spider 0.27 request window comparisons">
<h2>When should I refill the request window?</h2>
<p>For HTTP try <code>--rolling</code>. For HTTPS try <code>--window 64</code> with the matching helper. We kept the number of active requests at four for both Spider and Python (aiohttp and lxml).</p>
<table class="spider-runs" aria-label="Median command and service times and sampled memory"><thead><tr><th scope="col">Client</th><th scope="col">Command (ms)</th><th scope="col">Service (ms)</th><th scope="col">Memory (MiB)</th></tr></thead><tbody>${rows}</tbody></table>
<p>On small pages without delays, rolling HTTP took 101 ms versus 52 ms for a fixed window. With larger pages, the wider HTTPS window used more memory. Each time in the table is the median of six local runs with four slow responses among 64 child pages. Command time includes startup. Service time covers the first child request through the last response becoming ready. A separate crawl of 257 pages measured memory with no added delays. The last column shows the median sampled peak across the process tree, including the HTTPS helper. Sampling can miss brief peaks.</p>
<p><a href="${repo}/blob/main/benchmarks/refill_memory/RESULTS.md">Check the uniform delays, sustained throughput and memory measurements</a></p></section>`;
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
<p>We used these pages during development. We set aside 212 pages on other sites for the separate comparison above. The larger input limit applies to one saved file. Neither score tests whether a code block still runs or whether the columns in a table line up.</p>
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
  return `${await storyBodies(repo)}${await mixedCrawls(repo)}${await publishers(repo)}${await regions(repo)}${await historicalNews(repo)}${await newsReplay(repo)}${await development(repo)}${await markdownStructure(repo)}${await unfamiliar(repo)}${await peakMemory(repo)}${await scheduling(repo)}${await rollingTrial(repo)}${await refills(repo)}${await refinements(repo)}${await mixedPages(repo)}${await fieldsAndWindows(repo)}${await firstComparison(repo)}<section id="body-replay" aria-label="Reader replay on known articles">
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
