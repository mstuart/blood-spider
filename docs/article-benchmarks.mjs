import { readFile } from "node:fs/promises";

const readers = {
  article: "Spider article",
  markdown: "Spider Markdown 0.4",
  trafilatura_live: "Trafilatura 2.4",
};

function scoreTable(entries, label, pages, esc) {
  const rows = entries.map(
    ({ name, live, score }) =>
      `<tr${name === "article" ? ' class="spider-score"' : ""}><th scope="row">${esc(live ? readers[name] : name)}${live ? "" : " *"}</th><td>${score.f1.toFixed(4)}</td><td>${score.precision.toFixed(3)}</td><td>${score.recall.toFixed(3)}</td><td>${Math.round(pages * score.accuracy)}</td></tr>`
  );
  return `<table class="spider-runs article-scores" aria-label="${label}"><thead><tr><th scope="col">Reader</th><th scope="col">F1</th><th scope="col"><abbr title="Precision">Prec.</abbr></th><th scope="col">Recall</th><th scope="col">Exact</th></tr></thead><tbody>${rows.join("")}</tbody></table>`;
}

function panel(data, split, id, description, pages, esc) {
  const entries = Object.entries({ ...data.archived, ...data.live })
    .map(([name, value]) => ({
      name,
      live: Object.hasOwn(data.live, name),
      score: value.scores[split],
    }))
    .sort((a, b) => b.score.f1 - a.score.f1);
  const first = entries.slice(0, 6);
  const rest = entries.slice(6);
  return `<div data-panel="${id}" ${id === "blind" ? "" : "hidden"}>
    <p>${description}</p>
    ${scoreTable(first, "Top six article readers", pages, esc)}
    <details><summary>Show the other ${rest.length} results</summary>
    ${scoreTable(rest, "Remaining article readers", pages, esc)}</details>
  </div>`;
}

export async function articleComparison(repo, esc) {
  const load = async (name) =>
    JSON.parse(await readFile(`../benchmarks/articles/${name}.json`, "utf8"));
  const { live } = JSON.parse(
    await readFile("../benchmarks/snippets/results.json", "utf8")
  );
  const { live: release } = JSON.parse(
    await readFile("../benchmarks/snippets/reviewed.json", "utf8")
  );
  const finalTest = release.article.scores.test;
  const otherTest = release.trafilatura_live.scores.test;
  const spider = live.article.scores.all;
  const other = live.trafilatura_live.scores.all;
  const [initial, reviewed] = await Promise.all([
    load("results"),
    load("reviewed"),
  ]);
  return `<section aria-labelledby="articles" class="readers">
    <h2 id="articles"><a href="#articles">Article text</a></h2>
    <p>How much of the story does each reader keep? Precision penalizes extra words. Recall penalizes missing words. F1 balances the two. Exact counts pages that match the reference word sequence.</p>
    <div class="workload" role="group" aria-label="Article evaluation">
    <button type="button" data-reading="blind" aria-pressed="true">First pass</button>
    <button type="button" data-reading="reviewed" aria-pressed="false">After review</button>
    <button type="button" data-reading="all" aria-pressed="false">All pages</button></div>
    <div aria-live="polite">
    ${panel(initial, "test", "blind", "116 pages held out during development. Only this first Spider run was blind. The difference from Trafilatura falls within sampling uncertainty.", 116, esc)}
    ${panel(reviewed, "test", "reviewed", "The same 116 pages after we reviewed errors and revised Spider. Use these scores to inspect the changes.", 116, esc)}
    ${panel(reviewed, "all", "all", "All 181 pages, including 65 development pages. Spider had access to the answers during development and review. This ranking cannot predict who wins on new sites.", 181, esc)}
    </div>
    <p class="score-key">* Archived output from Scrapinghub. We ran three readers locally and rescored 34 archived outputs. Small differences in F1 may come from the sample of pages.</p>
    <h3 id="languages"><a href="#languages">Does it generalize across languages?</a></h3>
    <p>On its first pass over 1,018 different pages in 28 languages, Spider scored <strong>${spider.f1.toFixed(4)} F1</strong> and Trafilatura scored <strong>${other.f1.toFixed(4)}</strong>. Spider missed ${spider.fn} required snippets and kept ${spider.fp} unwanted ones. Trafilatura missed ${other.fn} and kept ${other.fp}. We counted every page, including ${spider.abstained} abstentions and ${spider.errors} resource-limit errors from Spider.</p>
    <p>We then used 388 pages to improve the reader. On the remaining 630, the release scored <strong>${finalTest.f1.toFixed(4)} F1</strong> against Trafilatura’s <strong>${otherTest.f1.toFixed(4)}</strong>. Spider kept nine fewer unwanted passages and missed 33 more required ones than Trafilatura. We already knew the first round’s overall result when we split the pages.</p>
    <p>At the first run these pages were new to Spider. Trafilatura uses them for regression testing. This test checks selected passages, so compare its scores separately from the full articles above.</p>
    <div class="resources"><a href="${repo}/tree/main/benchmarks/articles">Scores and method</a><a href="${repo}/tree/main/benchmarks/snippets">Independent multilingual test</a><a href="articles.html">Read an article</a></div>
  </section>`;
}
