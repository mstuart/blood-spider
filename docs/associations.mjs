import { readFile } from "node:fs/promises";

const read = async (file) =>
  JSON.parse(await readFile(`../benchmarks/${file}/results.json`, "utf8"));

export async function associations(repo) {
  const [prices, reader, previous] = await Promise.all([
    read("associations"),
    read("depth"),
    read("wcxb"),
  ]);
  const links = `${repo}/tree/v0.15.0/benchmarks`;
  const rows = [
    ["old.recover", "Spider 0.14 with recovery"],
    ["current.strict", "Spider 0.15 strict"],
    ["current.recover", "Spider 0.15 with recovery"],
    ["keyed", "Custom ElementTree reader"],
  ].map(([key, name]) => {
    const result = prices.summary[key];
    return `<tr><th scope="row">${name}</th><td>${result.correct}</td><td>${result.wrong}</td><td>${result.withheld}</td><td>${result.withheld_valid}</td></tr>`;
  });
  const prior = previous.readers.candidate.scores;
  const now = reader.scores;
  return `<section id="grouped-prices" aria-label="Spider 0.15 comparisons">
<h2>Does a price still belong to the right label?</h2>
<p>We generated 294 checks for grouped tables and prices with multi-part labels. The source records supplied 222 valid prices. In the other 72 cases, a changed, missing or ambiguous label meant the reader should withhold the value.</p>
<table class="spider-runs" aria-label="Grouped price checks">
<thead><tr><th scope="col">Reader</th><th scope="col">Correct</th><th scope="col">Wrong</th><th scope="col">Withheld</th><th scope="col">Valid prices withheld</th></tr></thead>
<tbody>${rows.join("")}</tbody></table>
<p>Recovery used <code>--recover-at 75</code>. Strict mode flags changes for review. The custom reader knew the fixture layout. <a href="${links}/associations">Review the cases and reproduce the comparison</a>.</p>
<h3>What changed on deeply nested articles?</h3>
<p>On a replay of 150 previously scored WCXB pages, the reader returned text for one more page. Only 23.94% of the words on that page matched the reference. Overall word F1 rose from ${prior.word.f1.toFixed(4)} to ${now.word.f1.toFixed(4)}. Four-word sequence F1 fell from ${prior.four.f1.toFixed(4)} to ${now.four.f1.toFixed(4)}. <a href="${links}/depth">Check the changed result</a>.</p>
</section>`;
}
