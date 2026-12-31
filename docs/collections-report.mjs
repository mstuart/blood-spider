import { readFile } from "node:fs/promises";

export async function directories(repo) {
  const { evaluation } = JSON.parse(
    await readFile("../benchmarks/collections/results.json", "utf8")
  );
  const { groups } = JSON.parse(
    await readFile("../benchmarks/controls/results.json", "utf8")
  );
  const { filtered, both } = groups.evaluation.scores;
  const { ids, scores, bootstrap } = evaluation;
  const { delta, low, high } = bootstrap.collection_minus.trafilatura;
  const rows = [
    ["collection", "Spider collection"],
    ["article", "Spider article"],
    ["trafilatura", "Trafilatura 2.4"],
  ].map(([key, name]) => {
    const { word, empty } = scores.all[key];
    if (evaluation.readers[key].length !== ids.length) {
      throw new Error("Missing collection prediction");
    }
    return `<tr><th scope="row">${name}</th><td>${word.f1.toFixed(4)}</td><td>${word.precision.toFixed(4)}</td><td>${word.recall.toFixed(4)}</td><td>${empty}</td></tr>`;
  });
  const source = `${repo}/tree/v0.18.0/benchmarks/collections`;
  return `<section id="directories" aria-label="Listings and collections">
<h2>How much of a directory does Spider keep?</h2>
<p>Short links often carry the information you need on a directory page. We froze Spider 0.18 and the scoring rules before measuring ${ids.length} pages on ${bootstrap.domains} domains from WCXB. We used 72 other pages to develop the reader.</p>
<table class="spider-runs" aria-label="Listings and collections on separate domains">
<thead><tr><th scope="col">Reader</th><th scope="col">Mean word F1</th><th scope="col">Precision</th><th scope="col">Recall</th><th scope="col">No text</th></tr></thead>
<tbody>${rows.join("")}</tbody></table>
<p>Spider collection kept more reference words. Trafilatura included less unrelated text as a share of its output. Both Spider readers rejected one page over 2 MiB. That page and every other missing prediction count as zero.</p>
<p>Spider collection led Trafilatura by ${delta.toFixed(4)} in mean word F1. The 95% interval ran from ${low.toFixed(4)} to ${high.toFixed(4)} after resampling whole domains. These results cover 59 listings and 31 collections. For long stories, see the separate article tests below.</p>
<p><a href="${source}">Review the sample and repeat the test</a></p>
<h3>What changed on replay?</h3>
<p>Spider 0.19 can omit likely menus, filters and sorting links. On the same ${ids.length} pages, filtering improved word F1 on ${filtered.all.wins} pages and reduced it on ${filtered.all.losses}. Mean precision reached ${filtered.all.candidate.word.precision.toFixed(4)} and recall fell to ${filtered.all.candidate.word.recall.toFixed(4)}. We kept the option off by default.</p>
<p>Allowing larger saved files as well recovered the oversized page. Both options together scored ${both.all.candidate.word.f1.toFixed(4)} mean word F1. This <a href="${repo}/tree/v0.19.0/benchmarks/controls">development replay</a> reuses pages that informed the work.</p>
</section>`;
}
