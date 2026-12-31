import { readFile } from "node:fs/promises";

const read = async (file) =>
  JSON.parse(await readFile(`../benchmarks/${file}.json`, "utf8"));

export async function latestReaders(repo) {
  const [test, layouts, bodies, ingest] = await Promise.all([
    read("wcxb/results"),
    read("unseen/layouts"),
    read("bodies/results"),
    read("ingest/million"),
  ]);
  const links = `${repo}/tree/v0.14.0/benchmarks`;
  const labels = [
    ["candidate", "Spider 0.14 candidate"],
    ["previous", "Spider 0.13"],
    ["trafilatura", "Trafilatura 2.4"],
  ];
  const rows = labels.map(([key, label]) => {
    const { scores, rows: samples } = test.readers[key];
    if (samples.length !== 150) {
      throw new Error("Expected 150 article predictions");
    }
    return `<tr><th scope="row">${label}</th><td>${scores.word.f1.toFixed(4)}</td><td>${scores.word.precision.toFixed(4)}</td><td>${scores.word.recall.toFixed(4)}</td><td>${scores.exact}</td><td>${scores.empty}</td></tr>`;
  });
  const imports = ingest.tests["1000000/100"].median;
  const { summary } = bodies.workloads.large;
  const mib = (key) => (summary[key].rss_kib / 1024).toFixed(1);
  return `<section id="wcxb" aria-label="Spider 0.14 comparisons">
<h2>How well did Spider read articles on new sites?</h2>
<p>We checked 150 WCXB articles on ${test.bootstrap.domains} domains after excluding duplicates and sites used in development or earlier tests. Spider matched more complete articles. Trafilatura had the higher mean word F1. Both Spider builds skipped one article and hit a reader limit on another. Those pages scored zero.</p>
<table class="spider-runs" aria-label="WCXB article scores"><thead><tr><th scope="col">Reader</th><th scope="col">Mean F1</th><th scope="col">Precision</th><th scope="col">Recall</th><th scope="col">Exact</th><th scope="col">Empty</th></tr></thead><tbody>${rows.join("")}</tbody></table>
<p>We computed word F1 for each article and averaged all 150 scores. The 95% interval for the difference between Spider and Trafilatura includes zero. The sample leaves the ranking on other domains uncertain. <a href="${links}/wcxb">Review the sample and scoring rules</a>.</p>
<p>On the earlier Dragnet pages, the new layout check recovered ${Object.keys(layouts.changes.holdout).length} previously missed articles. These pages helped diagnose the problem. We now use them for regression tests. <a href="${links}/unseen/diagnostics.md">Inspect the missed layouts</a>.</p>
<h3>Memory and scheduling in development builds</h3>
<p>For 16 pages of about 1.46 MB each over HTTPS, median peak memory fell from ${mib("https-window")} to ${mib("https-borrow")} MiB. The median crawl took longer. <a href="${links}/bodies">Compare both response sizes and transports</a>.</p>
<p>Importing one million URLs took a median of ${(imports.old / 1000).toFixed(2)} seconds on Spider 0.13 and ${(imports.new / 1000).toFixed(2)} seconds on the candidate. We measured only two pairs. A smaller workload reversed order on repeat. <a href="${links}/ingest">Check each queue trial</a>.</p>
</section>`;
}
