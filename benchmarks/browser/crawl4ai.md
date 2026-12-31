# Optional Crawl4AI browser comparison

Run from the repository root on Linux as a non-root user with Python 3.12, Crawl4AI 0.9.7, Python Playwright 1.66.1, lxml and cssselect. Supply an absolute path to an existing system Chromium executable with a working sandbox. The driver uses the public `AsyncWebCrawler` API and starts no external service. The benchmark does not need an API key or a browser download.

```sh
export CHROMIUM_PATH="$(command -v chromium)"
python3 -B benchmarks/browser/crawl4ai_bench.py 3 > /tmp/crawl4ai.json
```

This standalone experiment uses the same six page paths, response markup, 50 ms JavaScript update, title selector and sequential order as [the browser benchmark](README.md). A local Python HTTP/1.1 server replaces the Node fixture server. Each round starts a new Python worker and one Chromium process. The worker opens six pages in sequence with cache disabled and waits up to five seconds for `h1.ready`. lxml extracts headings from the rendered HTML returned by Crawl4AI. The driver checks every HTTP status, URL, heading, document request and browser launch.

Read both of these fields when interpreting a trial.

- `verified` counts exact titles in the returned HTML. Any missing, additional, or incorrect title fails the run.
- `successfulPages` counts results for which Crawl4AI also set `success` to true. The `failures` array preserves the library's messages. Its content checks can flag a small HTTP 200 page even when the requested heading is present. Treat a flagged result as a framework failure when an application requires that success signal.

As in the main benchmark, `elapsedMs` includes worker startup, imports, crawling, extraction and shutdown. It excludes fixture setup. Crawl4AI also processes the page content internally. The local Python server, import overhead and extra processing make direct speed comparisons approximate. Each trial links the system browser into a private, temporary Playwright directory. The worker sets `CRAWL4AI_CHROMIUM_SANDBOX=true` and checks the actual launch arguments through the browser creation hook. Python network access is limited to loopback and Chromium name resolution is restricted to the fixture address.

The measured environment reused an installed Python Playwright distribution and installed the Crawl4AI wheel with only the dependencies used by the browser code path. No model, hosted fallback, external site or additional browser was used. This optional report is separate from the original browser results and CI verification.

## Three-round local observation

On Chromium 156.0.8078.79, Python 3.12.14 and lxml 6.2.1, every trial used one browser and six document requests. All 36 returned HTML documents contained exactly the expected title. Crawl4AI marked all 36 results unsuccessful because its structural check found only 10 visible characters on each page. Median wall times were 6,988 ms for six static pages and 6,628 ms for the mixed workload. These timings include the failure classifications. They do not establish how long a successful production crawl would take.

In the [archived run](../field/results/crawl4ai.json), all 36 requested headings were present. Crawl4AI marked all 36 results unsuccessful because the fixtures had minimal visible text. We report this separately and exclude these times from the successful rendering comparisons.
