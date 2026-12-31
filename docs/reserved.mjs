import { readFile } from "node:fs/promises";

export async function reserved(repo) {
  const report = JSON.parse(
    await readFile("../benchmarks/reserved/results.json", "utf8")
  );
  const replay = JSON.parse(
    await readFile("../benchmarks/slots/results.json", "utf8")
  );
  const { splits } = JSON.parse(
    await readFile("../benchmarks/figures/results.json", "utf8")
  );
  const { bootstrap, ids, readers } = report;
  const { delta, low, high } = bootstrap.word_f1_differences.trafilatura;
  const rows = [
    ["candidate", "Spider 0.16"],
    ["previous", "Spider 0.15"],
    ["trafilatura", "Trafilatura 2.4"],
  ].map(([key, label]) => {
    const { scores, rows: pages } = readers[key];
    if (pages.length !== ids.length) {
      throw new Error("Missing reserved article prediction");
    }
    return `<tr><th scope="row">${label}</th><td>${scores.word.f1.toFixed(4)}</td><td>${scores.word.precision.toFixed(4)}</td><td>${scores.word.recall.toFixed(4)}</td><td>${scores.exact}</td><td>${scores.empty}</td></tr>`;
  });
  return `<section id="reserved-domains" aria-label="Previously unscored domains">
<h2>What happens on previously unscored sites?</h2>
<p>We checked ${ids.length} articles from ${bootstrap.domains} domains in the WCXB development collection. We screened these pages mechanically for overlap, then fixed the sample and reader builds before scoring. We set aside another 295 articles for future tests.</p>
<table class="spider-runs" aria-label="Reserved domain article scores">
<thead><tr><th scope="col">Reader</th><th scope="col">Mean word F1</th><th scope="col">Precision</th><th scope="col">Recall</th><th scope="col">Exact</th><th scope="col">Empty</th></tr></thead>
<tbody>${rows.join("")}</tbody></table>
<p>Spider matched more articles exactly. Trafilatura had higher mean word F1 and returned text for every article. Both Spider builds returned the same text and missed ${readers.candidate.scores.abstentions} articles. Each miss scored zero. All ${ids.length} pages count in the mean.</p>
<p>The mean difference for Spider 0.16 minus Trafilatura was ${delta.toFixed(4)}. The 95% interval from resampling whole domains ran from ${low.toFixed(4)} to ${high.toFixed(4)}. <a href="${repo}/tree/main/benchmarks/reserved">Check the sample, outputs and scoring rules</a>.</p>
<h3>What changed after review?</h3>
<p>A later reader recovered ${Object.keys(replay.changes).length} of the missed articles after checking for stories within populated layout placeholders. It scored ${replay.scores.word.f1.toFixed(4)} mean word F1 and still missed ${replay.scores.abstentions} articles. These pages informed the change, so the second result measures a regression test. <a href="${repo}/tree/main/benchmarks/slots">Compare both recovered articles</a>.</p>
<p>Reading tables inside figures improved ${Object.keys(splits.dev.changes).length} of these articles. Mean word F1 rose to ${splits.dev.scores.word.f1.toFixed(4)}. Spider still missed ${splits.dev.scores.abstentions} articles. On a separate 150-page replay, F1 reached ${splits.test.scores.word.f1.toFixed(4)} with a small drop in precision. <a href="${repo}/tree/main/benchmarks/figures">Inspect every change on both sets</a>.</p>
</section>`;
}
