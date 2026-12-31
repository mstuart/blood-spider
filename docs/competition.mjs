import { readFile } from "node:fs/promises";

const ms = (run) => run.median_ms.toFixed(2);

function scoreRow(label, total, before, after, library, other) {
  return `<tr><th scope="row">${label}</th><td>${before}/${total}</td><td>${after}/${total}</td><td>${library} ${other}/${total}</td></tr>`;
}

function titleRow(label, run) {
  return `<tr><th scope="row">${label}</th><td>${ms(run)}</td><td>${run.output_bytes.toLocaleString("en-US")}</td></tr>`;
}

export async function competition(repo) {
  const { rounds } = JSON.parse(
    await readFile("../benchmarks/competition/results.json", "utf8")
  );
  const [first] = rounds;
  const { links, metadata, sitemap, tables, values } = rounds.at(-1);
  const titles = [
    ["0.9 default", first.values.spider],
    ["0.10 default", values.spider],
    ["0.10 <code>--values</code>", values.spider_values],
    ["Scrapling", values.scrapling],
    ["lxml", values.lxml],
  ];
  if (
    titles.some(([, run]) => run.exact !== 1000) ||
    tables.spider_batch.passed !== tables.spider.passed ||
    metadata.spider_batch.correct !== metadata.spider.correct
  ) {
    throw new Error("Output modes disagree on the 0.10 comparison");
  }
  const scores = [
    scoreRow(
      "Product links",
      links.expected.length,
      first.links.spider.correct,
      links.spider.correct,
      "Scrapy",
      links.scrapy.correct
    ),
    scoreRow(
      "Sitemaps",
      sitemap.cases,
      first.sitemap.spider.correct,
      sitemap.spider.correct,
      "Scrapy",
      sitemap.scrapy.correct
    ),
    scoreRow(
      "Article fields",
      metadata.total,
      first.metadata.spider.correct,
      metadata.spider.correct,
      "Trafilatura",
      metadata.trafilatura.correct
    ),
    scoreRow(
      "Markdown tables",
      tables.cases,
      first.tables.spider.passed,
      tables.spider.passed,
      "markdownify",
      tables.markdownify.passed
    ),
  ];
  return `<section id="competition" aria-label="Spider 0.10 comparison">
<h2>What changed in Spider 0.10?</h2>
<p>We tested Spider 0.9 and 0.10 on the same synthetic examples. We used these examples to develop the changes, so the counts describe these cases only.</p>
<table class="spider-runs" aria-label="Correct results by task"><thead><tr><th>Task</th><th>0.9</th><th>0.10</th><th>Python library</th></tr></thead><tbody>${scores.join("")}</tbody></table>
<p>For product links, we checked destinations from <code>data-url</code> in order. Each sitemap had to return the complete ordered URL list. We scored article titles, authors, dates, and canonical URLs separately. A Markdown table passed only if every row and cell matched after rendering with cmark-gfm.</p>
<h3>Extract 1,000 titles from one file</h3>
<p>All five methods returned the same 1,000 titles in order. Use <code>--values</code> for a JSON array of strings. The default includes a key and validation details for each result.</p>
<table class="spider-runs" aria-label="Title extraction time and output size"><thead><tr><th>Output</th><th>Median (ms)</th><th>Bytes</th></tr></thead><tbody>${titles.map(([label, run]) => titleRow(label, run)).join("")}</tbody></table>
<h3>Convert ${tables.cases} tables to Markdown</h3>
<p>Spider 0.10 took a median of ${ms(tables.spider)} ms for all ${tables.cases} pages with one process per page and ${ms(tables.spider_batch)} ms in one batch. Both modes passed ${tables.spider.passed} of ${tables.cases} cases. The median for markdownify was ${ms(tables.markdownify)} ms.</p>
<p>Spider timings include CLI startup. The title test and individual table conversions read local files. The batch test sent all pages to <code>spider batch markdown</code> over standard input and included JSON encoding and decoding. Each Python benchmark reused its interpreter. Scrapling and lxml read the file on each pass, while markdownify started with strings in memory. These local timings describe the workflows and do not establish which library is faster.</p>
<p><a href="${repo}/tree/v0.10.0/benchmarks/competition">Inspect the test cases and raw measurements</a></p>
</section>`;
}
