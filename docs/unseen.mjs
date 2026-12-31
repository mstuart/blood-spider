import { readFile } from "node:fs/promises";

export async function unseen(repo) {
  const { pages, readers, bootstrap } = JSON.parse(
    await readFile("../benchmarks/unseen/holdout.json", "utf8")
  );
  const rows = ["spider", "previous", "trafilatura"].map((key) => {
    const { version, scores, rows: samples } = readers[key];
    if (samples.length !== pages || scores.errors || pages !== 292) {
      throw new Error("Incomplete held-out reader comparison");
    }
    const label =
      key === "trafilatura"
        ? `Trafilatura ${version}`
        : version.replace("spider ", "Spider ");
    return `<tr><th scope="row">${label}</th><td>${scores.f1.toFixed(4)}</td><td>${scores.precision.toFixed(4)}</td><td>${scores.recall.toFixed(4)}</td><td>${scores.exact}</td><td>${scores.empty}</td></tr>`;
  });
  const { low, high } = bootstrap.f1_differences.trafilatura;
  return `<section id="held-out" aria-label="Held-out article comparison">
<h2>How much article text did Spider miss on unfamiliar sites?</h2>
<p>After freezing the reader, we compared ${pages} pages from ${bootstrap.domains} domains that were absent from development. Both versions of Spider returned identical text. They made fewer incorrect additions than Trafilatura, but returned no article on ${readers.spider.scores.empty} pages across three domains. If missing articles are costly, check empty results before accepting a batch.</p>
<table class="spider-runs" aria-label="Article extraction on held-out domains"><thead><tr><th scope="col">Reader</th><th scope="col">F1</th><th scope="col">Precision</th><th scope="col">Recall</th><th scope="col">Exact</th><th scope="col">Empty</th></tr></thead><tbody>${rows.join("")}</tbody></table>
<p>Precision measures how much of the output belongs to the article. Recall measures how much of the reference text the reader found. F1 combines the two. The 95% interval for Spider’s F1 minus Trafilatura’s spans ${low.toFixed(4)} to ${high.toFixed(4)} when resampling whole domains. This sample can’t establish a winner for other sites.</p>
<p><a href="${repo}/tree/v0.13.0/benchmarks/unseen">Review the split, results and examples of missed articles</a></p></section>`;
}
