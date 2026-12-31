import { readFile } from "node:fs/promises";

const read = async (name) =>
  JSON.parse(await readFile(`../benchmarks/iterations/${name}.json`, "utf8"));

const areas = [
  ["reader", "Article metadata"],
  ["markup", "Markup and XPath"],
  ["crawl", "Crawling and feeds"],
];

function count(tests, area) {
  const cases = Object.entries(tests).filter(([name]) => name.startsWith(area));
  if (cases.length !== 5) {
    throw new Error(`Missing cases for ${area}`);
  }
  const hits = cases.reduce((n, [, item]) => n + item.scores.spider, 0);
  const total = cases.reduce((n, [, item]) => n + item.total, 0);
  return `${hits}/${total}`;
}

export async function iterations(repo) {
  const { tests: before } = await read("baseline");
  const { tests: after } = await read("release");
  const rows = areas.map(
    ([area, label]) =>
      `<tr><th scope="row">${label}</th><td>${count(before, area)}</td><td>${count(after, area)}</td></tr>`
  );
  const { many, selection, mixed } = after;
  return `<section id="iterations" aria-label="Spider 0.11 comparison">
<h2>What changed in Spider 0.11?</h2>
<p>We fixed gaps in five rounds, then ran the same 102 checks on both versions. They cover individual metadata fields, rendered Markdown, XPath results and crawler behavior. We chose these cases while developing the fixes. They measure regressions on these examples only.</p>
<table aria-label="Results on the new regression cases"><thead><tr><th>Checks</th><th>0.10.1</th><th>0.11.0</th></tr></thead><tbody>${rows.join("")}</tbody></table>
<h3>When does batching help?</h3>
<p>On 1,000 small saved pages, <code>batch css</code> returned both titles from every page in ${many.spider_ms.toFixed(2)} ms. Scrapling took ${many.scrapling_ms.toFixed(2)} ms and lxml took ${many.lxml_ms.toFixed(2)} ms. On 100 pages lxml finished in ${selection.lxml_ms.toFixed(2)} ms and Spider took ${selection.spider_ms.toFixed(2)} ms.</p>
<p>On 100 pages with different base URLs, <code>batch links</code> took ${mixed.spider_ms.toFixed(2)} ms and Scrapy took ${mixed.scrapy_ms.toFixed(2)} ms. Both found every expected destination. Neither made a network request.</p>
<p>These are local medians of seven runs for 100 pages and nine for 1,000. Spider started a process each time. Python reused its interpreter. The host was shared and timings varied.</p>
<p><a href="${repo}/tree/v0.11.0/benchmarks/iterations">Read the five comparisons and rerun them</a></p></section>`;
}
