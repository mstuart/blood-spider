import { readFile } from "node:fs/promises";

export async function transfer(repo) {
  const { count, https, rounds } = JSON.parse(
    await readFile("../benchmarks/poolstore/peer.json", "utf8")
  );
  const rows = [
    ["pipe", "Spider with pipes"],
    ["memfd", "Spider with memory-backed transfers"],
    ["peer", "Python with aiohttp and lxml"],
  ].map(([key, name]) => {
    const stats = https.summary[key];
    if (https.rows.filter((row) => row.case === key).length !== rounds) {
      throw new Error("Missing HTTPS comparison");
    }
    return `<tr><th scope="row">${name}</th><td>${stats.ms.toFixed(2)}</td><td>${stats.active_ms.toFixed(2)}</td><td>${stats.cpu_ms.toFixed(2)}</td></tr>`;
  });
  return `<section id="large-https" aria-label="Large HTTPS responses">
<h2>How quickly can Spider read large HTTPS responses?</h2>
<p>We crawled ${count} pages from a local HTTPS server with four connections. Each configuration ran ${rounds} times. The same Linux build of Spider 0.19 used pipes or a memory-backed file to transfer large responses. The Python crawler wrote shorter records as pages finished. All three returned the same URLs, headings and success flags.</p>
<table class="spider-runs" aria-label="Median time in milliseconds">
<thead><tr><th scope="col">Crawler</th><th scope="col">Total ms</th><th scope="col">From first request, ms</th><th scope="col">CPU ms</th></tr></thead>
<tbody>${rows.join("")}</tbody></table>
<p>The table shows median times. The total includes startup and output. Latency, server limits and smaller pages can change the result. The memory-backed option is off by default. Processes with access to worker descriptors can read and retain response bytes.</p>
<p><a href="${repo}/tree/v0.19.0/benchmarks/poolstore">Read the access warnings and reproduce the comparison</a></p>
</section>`;
}
