import { readFile } from "node:fs/promises";

const read = async (name) =>
  JSON.parse(await readFile(`../benchmarks/${name}/results.json`, "utf8"));

export async function streaming(repo) {
  const [updates, cards, depth, original, checked] = await Promise.all([
    read("changes"),
    read("cards"),
    read("depth"),
    read("wcxb"),
    read("checked"),
  ]);
  const links = `${repo}/tree/v0.16.0/benchmarks`;
  const numbers = new Intl.NumberFormat("en-US");
  const count = (n) => numbers.format(n);
  const [kept, extra] = Object.values(cards.changes)[0];
  const [previous, noise] = Object.values(depth.changes)[0];
  const ms = (key) => (checked.summary.median_ns[key] / 1e6).toFixed(2);
  const extraction = [
    ["Schema only", "schema"],
    ["Strict baseline", "strict"],
    ["Recovery at 75", "recover"],
  ].map(([name, mode]) => {
    const scores = checked.summary.counts[mode];
    return `<tr><th scope="row">${name}</th><td>${ms(`page.${mode}`)}</td><td>${ms(`batch.${mode}`)}</td><td>${scores.correct}</td><td>${scores.wrong}</td><td>${scores.withheld}</td></tr>`;
  });
  const rows = [
    ["Spider 0.15", depth.scores],
    ["Spider 0.16 candidate", cards.scores],
    ["Trafilatura 2.4", original.readers.trafilatura.scores],
  ].map(
    ([name, scores]) =>
      `<tr><th scope="row">${name}</th><td>${scores.word.f1.toFixed(4)}</td><td>${scores.four.f1.toFixed(4)}</td></tr>`
  );
  return `<section id="incremental" aria-label="Spider 0.16 comparisons">
<h2>How fast can Spider check 32 saved pages?</h2>
<p>We timed 32 separate CLI processes and two batches, one per layout. Each mode gave the same field values and statuses both ways. Times are medians over ${checked.rounds.length} rounds. Counts cover 294 price checks.</p>
<table class="spider-runs" aria-label="Checked extraction times and results"><thead><tr><th scope="col">Mode</th><th scope="col">Separate (ms)</th><th scope="col">Batch (ms)</th><th scope="col">Correct</th><th scope="col">Wrong</th><th scope="col">Withheld</th></tr></thead><tbody>${extraction.join("")}</tbody></table>
<p>The schema followed selectors even when their meaning changed. Recovery compared each page with a trusted baseline. A custom lxml reader that knew the layout returned the same 222 correct values as recovery in ${ms("lxml")} ms. It ran inside Python. The Spider times include process startup and output decoding. <a href="${links}/checked">Review the timing and scoring methods</a>.</p>
<h3>How much data does one late result add?</h3>
<p>Task 1 finished after ${count(updates.completed_before)} other tasks. The consumer had already copied those results. The next full export sent ${count(updates.export_bytes)} bytes. The incremental read sent ${count(updates.changes_bytes)} bytes. Applying the change produced the same records as a full export.</p>
<p>The first incremental read builds an index. In this test it added ${count(updates.index_growth_bytes)} bytes to the queue file. We measured the number of bytes each command wrote to standard output. <a href="${links}/changes">Reproduce the late completion</a>.</p>
<h3>Can a long crawl use less memory?</h3>
<p>In 72 paired trials with 1.46 MB responses, Spider 0.16 reduced peak memory every time. On 129 pages, median elapsed time fell from 268 to 207 ms over HTTP and rose from 533 to 657 ms over HTTPS. The results moved in the same directions on repeat. <a href="${links}/sustained">Compare memory and throughput with the Python client</a>.</p>
<h3>What did filtering repeated previews remove?</h3>
<p>One of 150 WCXB pages changed. Spider removed ${count(noise - extra)} extra words and lost ${count(previous - kept)} matching words. Only ${((100 * kept) / (kept + extra)).toFixed(2)}% of the words it kept on that page matched the reference. These pages had already been scored. <a href="${links}/cards">Review the precision tradeoff</a>.</p>
<table class="spider-runs" aria-label="WCXB article replay"><thead><tr><th scope="col">Reader</th><th scope="col">Mean word F1</th><th scope="col">Mean four-word F1</th></tr></thead><tbody>${rows.join("")}</tbody></table>
</section>`;
}
