import { readFile } from "node:fs/promises";

const read = async (name) =>
  JSON.parse(await readFile(`../benchmarks/windows/${name}.json`, "utf8"));

function rows(summary) {
  return [
    ["http_constant", "HTTP, uniform"],
    ["http_mixed", "HTTP, mixed"],
    ["https_constant", "HTTPS, uniform"],
    ["https_mixed", "HTTPS, mixed"],
  ]
    .map(([key, label]) => {
      const { baseline, fixed, window } = summary[key];
      const rates = [baseline, fixed, window].map(
        (run) => `<td>${Math.round(run.median_pages_per_s)}</td>`
      );
      return `<tr><th scope="row">${label}</th>${rates.join("")}</tr>`;
    })
    .join("");
}

export async function windows(repo) {
  const [crawl, pool] = await Promise.all(["results", "pool"].map(read));
  const { summary, rounds } = crawl;
  if (
    rounds.length !== 6 ||
    pool.rounds.length !== 9 ||
    [crawl, pool].some((run) => run.jobs !== 4 || run.window !== 16) ||
    rounds.some(
      ({ samples }) =>
        samples.length !== 12 ||
        samples.some(
          (s) => s.verified !== 65 || s.requests !== 66 || s.peak > 4
        )
    )
  ) {
    throw new Error("Incomplete request window measurements");
  }
  const { uniform, mixed } = pool.median_ms;
  return `<section id="windows" aria-label="Spider 0.13 request windows">
<h2>When does a request window help?</h2>
<p>Try <code>--jobs 4 --window 16</code> when some pages take longer than others. A fixed batch waits for all four requests to finish. A window queues up to 16 pages and reuses each of the four slots as soon as it opens. Spider still returns pages in discovery order, so a larger window can delay the first streamed result from that group.</p>
<p>These are median pages per second over six paired rounds on loopback. Higher is faster. Compare the two 0.13 columns to see the effect of scheduling alone.</p>
<table class="spider-runs" aria-label="Median pages per second by request schedule"><thead><tr><th scope="col">Workload</th><th scope="col">0.12 fixed</th><th scope="col">0.13 fixed</th><th scope="col">0.13 window</th></tr></thead><tbody>${rows(summary)}</tbody></table>
<p>With mixed delays, the window finished sooner than fixed batches on Spider 0.13 in ${summary.http_mixed.window_faster_than.fixed} of 6 HTTP rounds and ${summary.https_mixed.window_faster_than.fixed} of 6 HTTPS rounds. Request windows require <code>--delay-ms 0 --retries 0</code> and, for HTTPS, <code>--https-pool</code>. Only use them where the site permits that pace.</p>
<details><summary>How we timed the crawls</summary>
<p>Each process checked robots, fetched an index and 64 departure boards, and streamed 65 headings. Timing includes startup through exit. We verified every row afterward. The server waited 6 ms per board in the uniform runs. In mixed runs it waited 1 ms for 48 boards and 21 ms for 16, with the same total delay.</p>
<p>We also timed the HTTPS helper alone over nine rounds. With mixed delays, Spider 0.13 took ${mixed.fixed.toFixed(1)} ms with fixed batches and ${mixed.window.toFixed(1)} ms with a window. With uniform delays the medians were ${uniform.fixed.toFixed(1)} ms and ${uniform.window.toFixed(1)} ms. Remote servers can behave differently.</p></details>
<p><a href="${repo}/tree/v0.13.0/benchmarks/windows">Reproduce the crawls and inspect the samples</a></p></section>`;
}
