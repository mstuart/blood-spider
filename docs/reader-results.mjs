import { hash } from "node:crypto";
import { readFile } from "node:fs/promises";

const read = async (path, expected) => {
  const bytes = await readFile(`../benchmarks/${path}.json`);
  if (expected && hash("sha256", bytes) !== expected) {
    throw new Error(`The development run used a different ${path}.json`);
  }
  return JSON.parse(bytes.toString("utf8"));
};

const scoreRow = (reader, word, four) =>
  `<tr><th scope="row">${reader}</th><td>${word.toFixed(4)}</td><td>${four.toFixed(4)}</td></tr>`;

const scoreTable = (
  label,
  rows
) => `<table aria-label="${label}" class="spider-runs">
<thead><tr><th scope="col">Reader</th><th scope="col">Word F1</th><th scope="col">Four-token F1</th></tr></thead>
<tbody>${rows.join("")}</tbody></table>`;

const siteTable = (title, spider, peer) =>
  scoreTable(title, [
    scoreRow("Spider focus", spider.word.site_f1, spider.four.site_f1),
    scoreRow("Trafilatura", peer.word.site_f1, peer.four.site_f1),
  ]);

const pageCount = (n) => `${n} ${n === 1 ? "page" : "pages"}`;

function wordChanges(wins, losses, ties) {
  if (wins === 0 && losses === 0) {
    return `Word F1 matched Spider 0.66 on all ${ties} pages.`;
  }
  return `Compared with 0.66, word F1 rose on ${pageCount(wins)}, fell on ${losses}, and stayed the same on ${ties}.`;
}

const percent = (fraction) => `${(100 * fraction).toFixed(1)}%`;

const speedRow = (reader, speed, pss) =>
  `<tr><th scope="row">${reader}</th><td>${speed.toFixed(1)}</td><td>${(pss / 1024).toFixed(1)}</td></tr>`;

async function currentReaders(repo) {
  const [stories, sites] = await Promise.all([
    read("wcxb/guides65/article70"),
    read("wcxb/mixed_sites/focus70"),
  ]);
  const { pooled, timing } = stories.summary;
  const { mixed_sites: mixed, transfer } = sites.summary.groups;
  if (
    stories.identity.spider.version !== "spider 0.70.0" ||
    stories.identity.spider.sha256 !== sites.identity.binary_sha256.after ||
    stories.identity.previous.sha256 !== sites.identity.binary_sha256.before ||
    pooled.pages !== 775 ||
    mixed.pages !== 253 ||
    transfer.pages !== 102
  ) {
    throw new Error("Check the 0.70 reader builds and page groups");
  }
  const article = (name, row) => scoreRow(name, row.word_f1, row.four_f1);
  const {
    default: ordinary,
    resolve_streams: retry,
    trafilatura,
  } = pooled.readers;
  const speed = (name, row) =>
    speedRow(name, row.pages_s, row.retained_pss_kib);
  const { workers } = timing;
  const change = pooled.paired.default_minus_previous_default.word;
  return `<h3>Should I retry an empty article?</h3>
<p>Try <a href="articles.html#recover-a-story-split-across-saved-html"><code>--resolve-streams</code></a> if the saved file contains the missing paragraphs in separate fragments. On 775 known WCXB articles, Spider 0.70 left ${ordinary.empty} bodies empty by default and ${retry.empty} with the retry enabled. Trafilatura left ${trafilatura.empty} empty. Each page counts once. Empty answers and errors score zero.</p>
${scoreTable("Spider 0.70 on 775 articles", [
  article("Spider", ordinary),
  article("Spider with retry", retry),
  article("Trafilatura", trafilatura),
])}
<p>Compared with 0.69, word F1 rose on ${change.wins} articles, fell on ${change.losses} and stayed the same on ${change.ties}. Trafilatura led on the 150-article group. We used 330 of the 775 articles to develop the reader. None of these groups is a new independent test.</p>
<h3>How does focused Markdown compare?</h3>
<p>These results weight each site equally. We used 253 mixed pages to improve the reader. We checked 102 previously measured pages from 92 other sites separately.</p>
<p><strong>253 development pages</strong> · ${mixed.sites} sites</p>
${siteTable("Spider 0.70 on 253 mixed pages", mixed.readers.after, mixed.readers.trafilatura)}
<p><strong>102 other pages</strong> · ${transfer.sites} sites</p>
${siteTable("Spider 0.70 on 102 other mixed pages", transfer.readers.after, transfer.readers.trafilatura)}
<p>Trafilatura won more individual pages in both groups. Both 95% intervals for the word F1 difference by site include zero.</p>
<h3>How fast are the readers?</h3>
<p>We timed six rounds after a warmup. Compare readers on the same row group. The memory column shows median proportional set size after a pass. Peak memory can be higher.</p>
<table class="spider-runs" aria-label="Spider 0.70 speed and memory">
<thead><tr><th scope="col">Reader · pages</th><th scope="col">Pages/s</th><th scope="col">Retained MiB</th></tr></thead>
<tbody>${[
    speed("Spider · 775", workers.default),
    speed("With retry · 775", workers.resolve_streams),
    speed("Trafilatura · 775", workers.trafilatura),
    speed("Spider focus · 253", mixed.timing.after),
    speed("Trafilatura · 253", mixed.timing.trafilatura),
  ].join("")}</tbody></table>
<p><a href="${repo}/blob/v0.70.0/benchmarks/regions/READERS70.md">Check individual groups, errors, empty replies and results against Go Readability</a>.</p>`;
}

async function focusCosts(repo, prior) {
  const [initial, repeat, cost, articles] = await Promise.all([
    read("wcxb/mixed_sites/unchanged"),
    read("wcxb/mixed_sites/unchanged-repeat"),
    read("wcxb/mixed_sites/cost"),
    read("wcxb/guides65/cohorts68"),
  ]);
  const build = cost.identity.binary_sha256;
  if (
    cost.identity.spider !== "spider 0.68.0" ||
    articles.binaries.candidate.sha256 !== build ||
    cost.summary.pages !== 253 ||
    [initial, repeat].some(
      (run) =>
        run.identity.binary_sha256[0] !== prior ||
        run.identity.binary_sha256[1] !== build ||
        run.summary.pages !== cost.summary.pages ||
        run.summary.rounds !== 12
    )
  ) {
    throw new Error("Mismatched reader builds or workloads in the 0.68 report");
  }
  const savings = (run) =>
    percent(1 - run.summary.median_paired_068_ns_over_067_ns);
  const { spider, trafilatura } = cost.summary.timing.readers;
  const four = articles.pooled.mean_page_four_f1;
  return `<h3>How much time did Spider 0.68 save?</h3>
<p>On 253 mixed pages, Spider 0.68 returned the same Markdown and statuses as 0.67. Median paired time fell by ${savings(initial)} in the first 12 pairs and ${savings(repeat)} in the next 12. Individual runs varied. The table compares both readers on those pages in a separate run.</p>
<table class="spider-runs" aria-label="Spider 0.68 and Trafilatura on 253 mixed pages">
<thead><tr><th scope="col">Reader</th><th scope="col">Pages/s</th><th scope="col">Retained MiB</th></tr></thead>
<tbody>${speedRow("Spider 0.68", spider.pages_s, spider.median_retained_pss_kib)}${speedRow("Trafilatura", trafilatura.pages_s, trafilatura.median_retained_pss_kib)}</tbody></table>
<p>On 775 articles, averaging four-token F1 by page gives Spider ${four.spider.toFixed(4)} and Trafilatura ${four.trafilatura.toFixed(4)}. This counts all five of Spider’s empty answers as zero. Trafilatura leads on the 150-article group. <a href="${repo}/blob/v0.68.0/benchmarks/regions/READERS68.md">Check both scoring methods and every timing run</a>.</p>
<h3>How did we choose the pages?</h3>
<p>The comparisons below cover Spider 0.66 and 0.67. We report the first comparison on each sample separately from later work on the same pages.</p>`;
}

export async function readerResults(repo) {
  const [
    article,
    go,
    mixed,
    retained,
    speed,
    stories,
    replay,
    cohorts,
    development,
  ] = await Promise.all([
    read("reader_throughput/all67"),
    read("reader_throughput/go62"),
    read("regions/focus67"),
    read("reader_throughput/retained67"),
    read("regions/efficiency67"),
    read("wcxb/readers64/results67"),
    read("wcxb/guides65/results67"),
    read("wcxb/guides65/cohorts67"),
    read("wcxb/mixed_sites/development"),
  ]);
  const { identity, summary: current } = development;
  const [sites, plan] = await Promise.all([
    read("wcxb/mixed_sites/results", identity.baseline_sha256),
    read("wcxb/mixed_sites/freeze", identity.baseline_freeze_sha256),
  ]);
  const [transfer, transferPlan] = await Promise.all([
    read("wcxb/transfer/results"),
    read("wcxb/transfer/freeze"),
  ]);
  const screened = transfer.summary;
  const [floor, ceiling] = screened.word.site_interval_95;
  const first = sites.summary;
  const a = article.summary;
  const m = mixed.summary;
  const t = speed.summary;
  const { development330, comparison295 } = replay.summary.groups;
  if (
    identity.spider !== "spider 0.67.0" ||
    !identity.baseline_sha256 ||
    identity.spider !== stories.spider.version ||
    identity.binary_sha256 !== stories.spider.sha256 ||
    replay.binaries.candidate.sha256 !== stories.spider.sha256 ||
    cohorts.binaries.candidate.sha256 !== stories.spider.sha256 ||
    cohorts.pooled.pages !== 775 ||
    cohorts.pooled.domains !== 754 ||
    plan.spider !== "spider 0.66.0" ||
    plan.binary_sha256 !== replay.binaries.previous.sha256 ||
    plan.binary_sha256 !== cohorts.binaries.previous.sha256 ||
    sites.freeze_sha256 !== identity.baseline_freeze_sha256 ||
    transferPlan.binary_sha256 !== identity.binary_sha256 ||
    transferPlan.split !== "test" ||
    screened.pages !== 102 ||
    screened.sites !== 92 ||
    first.pages !== 253 ||
    first.sites !== 240 ||
    current.pages !== first.pages ||
    current.sites !== first.sites ||
    development330.pages !== 330 ||
    comparison295.pages !== 295 ||
    stories.summary.pages !== 150 ||
    stories.summary.domains !== 143 ||
    stories.spider.sha256 !== mixed.binary_sha256 ||
    a.pages !== 388 ||
    a.sites !== 305 ||
    go.summary.pages !== a.pages ||
    go.inputs_sha256 !== a.inputs_sha256 ||
    t.pages !== 128 ||
    m.pages !== 5593 ||
    m.sites !== 4611 ||
    mixed.rows_sha256 !== t.reference.rows_sha256 ||
    article.environment.binary_sha256 !== mixed.binary_sha256 ||
    speed.binary_sha256 !== mixed.binary_sha256 ||
    retained.summary.pages !== a.pages
  ) {
    throw new Error("Reader reports describe different builds or workloads");
  }
  const label = stories.summary.readers;
  const labeled = scoreTable("Labeled WCXB articles", [
    scoreRow("Spider article", label.article.word.f1, label.article.four.f1),
    scoreRow("Spider prose", label.prose.word.f1, label.prose.four.f1),
    scoreRow(
      "Trafilatura",
      label.trafilatura.word.f1,
      label.trafilatura.four.f1
    ),
  ]);
  const combined = cohorts.pooled;
  const totals = scoreTable("All previously studied WCXB articles", [
    ...["previous", "spider", "trafilatura"].map((key, index) =>
      scoreRow(
        ["Spider 0.66", "Spider 0.67", "Trafilatura"][index],
        combined.scores[key].word.f1,
        combined.scores[key].four.f1
      )
    ),
  ]);
  const historical = scoreTable("Article regression checks", [
    ...[development330, comparison295].flatMap(({ pages, scores }) =>
      [
        ["Spider 0.66", scores.previous],
        ["Spider 0.67", scores.candidate],
        ["Trafilatura", scores.trafilatura],
      ].map(([name, reader]) =>
        scoreRow(`${name} · ${pages}`, reader.word.f1, reader.four.f1)
      )
    ),
  ]);
  const news = scoreTable("Prose reader accuracy by page", [
    scoreRow("Spider prose", a.spider.word_f1, a.spider.four_f1),
    scoreRow("Go Readability", go.summary.word_f1, go.summary.four_f1),
    scoreRow("Trafilatura", a.trafilatura.word_f1, a.trafilatura.four_f1),
  ]);
  const peer = m.readers["trafilatura_2.4.0"];
  const focus = m.readers.candidate;
  const change = current.vs_spider_066.word;
  const [low, high] = current.word.site_interval_95;
  const gap = combined.intervals.word_f1_differences.trafilatura;
  const outcomes = combined.word_f1_by_page.previous;
  const base = `${repo}/blob/v0.67.0/benchmarks`;
  const times = [
    speedRow(
      "Spider · 150",
      label.article.pages_s,
      label.article.isolated_pss_kib
    ),
    speedRow(
      "Trafilatura · 150",
      label.trafilatura.pages_s,
      label.trafilatura.isolated_pss_kib
    ),
    ...["spider", "trafilatura"].map((name) =>
      speedRow(
        name === "spider" ? "Spider · 388" : "Trafilatura · 388",
        a[name].median_pages_s,
        retained.summary.median_retained[name].after_second_pass.pss_kib
      )
    ),
    ...["spider", "trafilatura"].map((name) =>
      speedRow(
        name === "spider" ? "Spider · 128" : "Trafilatura · 128",
        t.readers[name].pages_s,
        t.readers[name].median_retained_pss_kib
      )
    ),
    ...["spider", "trafilatura"].map((name) =>
      speedRow(
        name === "spider" ? "Spider · 253" : "Trafilatura · 253",
        current.timing.readers[name].pages_s,
        current.timing.readers[name].median_retained_pss_kib
      )
    ),
  ];
  return `<section id="readers" aria-label="Spider readers">
<h2>Which reader fits your pages?</h2>
<p>Use <code>article --text</code> for a single story, <code>prose --markdown</code> for a story with links, and the experimental <code>markdown --focus</code> reader for pages with tables or navigation. Word F1 penalizes missing and extra words. Four-token F1 also rewards keeping consecutive words together. Higher scores are better.</p>
${await currentReaders(repo)}
<details><summary>Earlier reader results for Spider 0.66 through 0.68</summary>
${await focusCosts(repo, identity.binary_sha256)}
<h3>253 pages from 240 screened sites</h3>
<p>We held these sites out for the first run with Spider 0.66. We chose the pages before running either reader. Other pages from the Web Content Extraction Benchmark (WCXB) had already informed development.</p>
${siteTable("First WCXB comparison by site, Spider 0.66", first.readers.spider, first.readers.trafilatura)}
<p>Spider led on forums and services. Trafilatura led on documentation and products. The overall word F1 difference was inconclusive with equal weight per site. Equal weight per page put Trafilatura ahead. <a href="${repo}/tree/v0.66.0/benchmarks/wcxb/mixed_sites">Review the first run and exclusions</a>.</p>
<h3>Spider 0.67 development check on the same pages</h3>
<p>We used these pages to refine how <code>--focus</code> handles glossary links and navigation menus. ${wordChanges(change.wins, change.losses, change.ties)} <a href="${repo}/blob/v0.67.0/docs/agents.md#verify-a-glossary-link">Verify a glossary link against the HTML</a>.</p>
${siteTable("WCXB development check by site, Spider 0.67", current.readers.spider, current.readers.trafilatura)}
<p>Against Trafilatura 2.4.0, Spider won ${pageCount(current.word.wins)}, lost ${current.word.losses}, and tied on ${current.word.ties} by word F1. Resampling sites gives a 95% interval of ${low.toFixed(4)} to ${high.toFixed(4)} for the difference in mean word F1 (Spider minus Trafilatura). <a href="${base}/wcxb/mixed_sites/development.json">Inspect the changes by page type</a>.</p>
<h3>Transfer check on ${screened.pages} pages from ${screened.sites} sites</h3>
<p>We fixed the selection rules before scoring other sites in the same collection. Only one product page qualified. This sample cannot settle how well Spider handles stores.</p>
${siteTable("WCXB transfer check by site, Spider 0.67", screened.readers.spider, screened.readers.trafilatura)}
<p>The 95% interval for Spider’s word F1 minus Trafilatura’s runs from ${floor.toFixed(4)} to ${ceiling.toFixed(4)}. <a href="${repo}/tree/v0.67.0/benchmarks/wcxb/transfer">Review both runs, including losses and empty results</a>.</p>
<h3>150 labeled articles from 143 sites</h3>
<p>On average, the article reader kept ${percent(label.article.word.recall)} of the reference words and Trafilatura kept ${percent(label.trafilatura.word.recall)}. Spider returned no text on ${pageCount(label.article.empty)}. Empty answers score zero on word F1.</p>
${labeled}
<p><a href="${base}/wcxb/readers64/results67.json">Compare all readers on the 150 articles</a></p>
<h3>625 other WCXB articles</h3>
<p>We used 330 articles to diagnose missing or repeated text. We also checked 295 articles scored in earlier releases. The groups share no sites.</p>
${historical}
<h3>All ${combined.pages} articles across ${combined.domains} sites</h3>
<p>We combined the three groups after seeing their results. Each article counts once. ${wordChanges(outcomes.win, outcomes.loss, outcomes.tie)}</p>
${totals}
<p>Spider returned no text on ${pageCount(combined.scores.spider.empty)}. Trafilatura returned text on ${combined.pages - combined.scores.trafilatura.empty} articles. The 95% interval for mean word F1 (Spider minus Trafilatura) runs from ${gap.low.toFixed(4)} to ${gap.high.toFixed(4)}. These intervals cannot account for tuning on known pages. <a href="${base}/wcxb/guides65/cohorts67.json">Check the combined scores and intervals</a>.</p>
<h3>388 mixed pages from 305 sites</h3>
<p>WebMainBench has no article labels for these pages. The reference can include text outside the main story. Each page counts equally.</p>
${news}
<p>Spider 0.67 and Trafilatura returned Markdown. Go Readability 2.1.3 returned plain text.</p>
<h3>5,593 pages with labeled regions from 4,611 sites</h3>
<p>Each site counts equally. We ran Spider on all pages and reused verified Trafilatura scores. Spider returned text on ${focus.statuses.ok.toLocaleString("en-US")} pages and Trafilatura on ${peer.statuses.ok.toLocaleString("en-US")}.</p>
${siteTable("Mixed-page accuracy by site", focus, peer)}
<h3>Speed and retained memory</h3>
<p>Compare readers within each workload. We timed warm local workers on 150 articles, 128 pages from the region study, and all 253 pages in the WCXB development check. The 388-page run includes the Python client. Times exclude startup, downloads, and browser rendering.</p>
<table class="spider-runs" aria-label="Warm readers on Linux"><thead><tr><th scope="col">Reader · pages</th><th scope="col">Pages/s</th><th scope="col">PSS (MiB)</th></tr></thead>
<tbody>${times.join("")}</tbody></table>
<p>Proportional set size (PSS) divides shared memory among the processes using it. We sampled after processing pages. Peak usage can be higher.</p>
<p><a href="${base}/regions/READERS67.md">Review the methods, page losses, and worker costs</a></p>
</details></section>`;
}
