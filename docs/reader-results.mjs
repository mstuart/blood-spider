import { readFile } from "node:fs/promises";

const read = async (path) =>
  JSON.parse(await readFile(`../benchmarks/${path}.json`, "utf8"));

const scoreRow = (reader, word, four) =>
  `<tr><th scope="row">${reader}</th><td>${word.toFixed(4)}</td><td>${four.toFixed(4)}</td></tr>`;

const scoreTable = (
  label,
  rows
) => `<table aria-label="${label}" class="spider-runs">
<thead><tr><th scope="col">Reader</th><th scope="col">Word F1</th><th scope="col">Four-token F1</th></tr></thead>
<tbody>${rows.join("")}</tbody></table>`;

const speedRow = (reader, speed, pss) =>
  `<tr><th scope="row">${reader}</th><td>${speed.toFixed(1)}</td><td>${(pss / 1024).toFixed(1)}</td></tr>`;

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
    sites,
    plan,
  ] = await Promise.all([
    read("reader_throughput/all66"),
    read("reader_throughput/go62"),
    read("regions/focus66"),
    read("reader_throughput/retained66"),
    read("regions/efficiency66"),
    read("wcxb/readers64/results66"),
    read("wcxb/guides65/results66"),
    read("wcxb/guides65/cohorts66"),
    read("wcxb/mixed_sites/results"),
    read("wcxb/mixed_sites/freeze"),
  ]);
  const a = article.summary;
  const m = mixed.summary;
  const t = speed.summary;
  const { development330, comparison295 } = replay.summary.groups;
  if (
    replay.binaries.candidate.sha256 !== stories.spider.sha256 ||
    cohorts.binaries.candidate.sha256 !== stories.spider.sha256 ||
    cohorts.pooled.pages !== 775 ||
    plan.binary_sha256 !== stories.spider.sha256 ||
    sites.summary.pages !== 253 ||
    sites.summary.sites !== 240 ||
    development330.pages !== 330 ||
    comparison295.pages !== 295 ||
    stories.summary.pages !== 150 ||
    stories.spider.sha256 !== mixed.binary_sha256 ||
    a.pages !== 388 ||
    go.summary.pages !== a.pages ||
    go.inputs_sha256 !== a.inputs_sha256 ||
    t.pages !== 128 ||
    m.pages !== 5593 ||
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
        ["Spider 0.65", "Spider 0.66", "Trafilatura"][index],
        combined.scores[key].word.f1,
        combined.scores[key].four.f1
      )
    ),
  ]);
  const historical = scoreTable("Article regression checks", [
    ...[development330, comparison295].flatMap(({ pages, scores }) =>
      [
        ["Spider 0.65", scores.previous],
        ["Spider 0.66", scores.candidate],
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
  const layouts = scoreTable("Mixed-page accuracy by site", [
    scoreRow("Spider focus", focus.word.site_f1, focus.four.site_f1),
    scoreRow("Trafilatura", peer.word.site_f1, peer.four.site_f1),
  ]);
  const screened = sites.summary;
  const transfer = scoreTable("Other WCXB page types by site", [
    ...["spider", "trafilatura"].map((key) =>
      scoreRow(
        key === "spider" ? "Spider focus" : "Trafilatura",
        screened.readers[key].word.site_f1,
        screened.readers[key].four.site_f1
      )
    ),
  ]);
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
        screened.timing.readers[name].pages_s,
        screened.timing.readers[name].median_retained_pss_kib
      )
    ),
  ];
  return `<section id="readers" aria-label="Spider 0.66 readers">
<h2>Which reader fits your pages?</h2>
<p>Try <code>article --text</code> for a story or <code>markdown --focus</code> for a page that mixes directions, tables, and unrelated links. We show the first comparison on 240 screened sites separately from the pages we used during development.</p>
<h3>150 labeled articles from 143 sites</h3>
<p>Trafilatura retained more of the reference text on average. Spider’s article reader returned one empty answer, which scored zero. Word F1 penalizes extra and missing words. Four-token F1 also rewards keeping nearby words together. Higher scores are better.</p>
${labeled}
<p>The article reader processed ${label.article.pages_s.toFixed(1)} pages/s and Trafilatura processed ${label.trafilatura.pages_s.toFixed(1)} in warm local workers. <a href="${repo}/blob/v0.66.0/benchmarks/wcxb/readers64/results66.json">Inspect the 150-page results</a>.</p>
<h3>Where did Spider 0.66 improve?</h3>
<p>We used 330 other WCXB articles to find missing or repeated text. Spider improved on ${development330.gains} and lost ground on ${development330.losses}. It still returned ${development330.scores.candidate.empty} empty answers. On a separate set of 295 previously scored articles, ${comparison295.unchanged} outputs stayed the same.</p>
${historical}
<h3>All ${combined.pages} articles across ${combined.domains} sites</h3>
<p>We combined the three groups after seeing their results. Each article counts once. Spider returned ${combined.scores.spider.empty} empty answers. Trafilatura returned text on every page. Spider’s average word F1 was slightly higher, but the 95% interval for the difference includes zero.</p>
${totals}
<p>All three article groups have informed development or previous measurements. <a href="${repo}/blob/v0.66.0/benchmarks/regions/READERS66.md">See the inputs, extra words, and worker costs</a>.</p>
<h3>388 mixed pages from 305 sites</h3>
<p>WebMainBench has no article labels for these pages. We used <code>prose --markdown</code> and gave each page equal weight. The reference can include content outside the main story.</p>
${news}
<p>Spider 0.66 and Trafilatura 2.4 returned Markdown. Go Readability 2.1.3 returned plain text. The prose reader’s lead over Trafilatura is small enough that the order could change on other sites.</p>
<h3>5,593 pages with labeled regions from 4,611 sites</h3>
<p>Each site counts equally. Spider returned text on every page. Trafilatura returned one empty answer, which scored zero.</p>
${layouts}
<h3>${screened.pages} pages from ${screened.sites} screened sites</h3>
<p>We selected documentation, product, service, and forum pages before running either reader. Each site counts once. By word F1, Spider won ${screened.word.wins} pages, lost ${screened.word.losses}, and tied ${screened.word.ties}.</p>
${transfer}
<p>Spider scored higher on forums and services. Trafilatura led on documentation and products. One Spider answer was empty. The site average was close, and weighting each page equally put Trafilatura ahead on word F1.</p>
<p><a href="${repo}/tree/v0.66.0/benchmarks/wcxb/mixed_sites">Check your page type and review the exclusions</a>. We used other pages from this collection in earlier tests.</p>
<h3>Speed and retained memory</h3>
<p>Compare readers within each workload. We timed local workers on all 150 labeled articles, warm Python clients on the 388-page sample and JSON Lines workers on a fixed sample of 128 mixed pages and all 253 pages in the new WCXB study. The tests exclude downloads and browser rendering.</p>
<table class="spider-runs" aria-label="Warm readers on Linux"><thead><tr><th scope="col">Reader</th><th scope="col">Pages/s</th><th scope="col">PSS (MiB)</th></tr></thead>
<tbody>${times.join("")}</tbody></table>
<p>Proportional set size (PSS) divides shared memory among the processes using it. We sampled after processing pages. Peak usage can be higher.</p>
<p><a href="${repo}/blob/v0.66.0/benchmarks/regions/READERS66.md">See page losses, uncertainty, and the Go timing comparison</a></p>
</section>`;
}
