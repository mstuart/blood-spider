import { readFile } from "node:fs/promises";

const RELEASE = /^spider 0\.\d+\.\d+$/u;

export async function predicateOrder(repo) {
  const { before, after, pages } = JSON.parse(
    await readFile("../benchmarks/positions/results.json", "utf8")
  );
  const rows = [before, after].map(({ counts, rows: queries, version }) => {
    if (
      counts.match + counts.wrong + counts.unsupported !==
      queries.length * pages
    ) {
      throw new Error("Incomplete XPath comparison");
    }
    if (!RELEASE.test(version)) {
      throw new Error("Unknown reader");
    }
    return `<tr><th scope="row">Spider ${version.slice(7)}</th><td>${counts.match}</td><td>${counts.wrong}</td><td>${counts.unsupported}</td></tr>`;
  });
  return `<section id="predicate-order" aria-label="XPath predicate order">
<h2>When should the first item count?</h2>
<p>If the first item is hidden, <code>//li[1][not(@hidden)]</code> returns nothing for that list. Moving the position to the end selects the first item without a hidden attribute. Earlier releases rejected the first expression.</p>
<table class="spider-runs" aria-label="Native XPath results compared with lxml">
<thead><tr><th scope="col">Version</th><th scope="col">Matched lxml</th><th scope="col">Wrong values</th><th scope="col">Unsupported</th></tr></thead><tbody>${rows.join("")}</tbody>
</table>
<p>We ran ${after.rows.length} expressions on each of two synthetic pages. The comparison checks ordered matches with one position per step. It covers a subset of XPath. <a href="${repo}/tree/v0.20.0/benchmarks/positions">Review all 94 cases and repeat the comparison</a>.</p>
</section>`;
}
