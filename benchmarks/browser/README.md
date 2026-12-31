# Compare selective rendering on loopback

Build the native `./spider` binary in the repository root first. Run as a non-root user with Node.js 22 or later and a working Chromium sandbox. Both reference drivers use the same Chromium executable as Spider.

```sh
npm ci --prefix renderer --ignore-scripts
npm ci --prefix benchmarks/browser --ignore-scripts
export CHROMIUM_PATH="$(command -v chromium)"
node benchmarks/browser/run.mjs 3 > /tmp/browser.json
node benchmarks/browser/summarize.mjs /tmp/browser.json
```

Use the path to your system Chrome or Chromium build if the command above does not select it. The round count defaults to 3 and accepts 1–20. A single round is enough to exercise the checks. Progress goes to stderr. The JSON records every sample, the Node and browser versions, and the pinned Playwright and Crawlee versions.

The runner starts a temporary server on IPv4 loopback. Each trial reads six unique small documents sequentially. The static workload has six ready titles. In the mixed workload, two titles appear after a 50 ms JavaScript update. Every driver has to return exactly one matching `h1.ready` text value per URL. A missing, extra, duplicated or wrong result fails the run. Timing does not affect pass or fail.

| Driver | Work per trial |
| --- | --- |
| `http` | Two three-page HTTP-only plans on the static workload |
| `auto` | Two three-page plans with HTTP validation and selective browser fallback |
| `browser` | Two three-page plans that always open Chromium |
| `pool-auto`, `pool-browser` | The corresponding two plans in one single-worker pool with a fresh context per plan |
| `playwright` | One Playwright process, one context and a new tab per page |
| `crawlee` | One Crawlee PlaywrightCrawler with concurrency 1 and its own browser pool |

For each trial the runner measures wall time across child startup, imports, extraction and shutdown. It rotates the driver order each round. `documents` counts GETs for fixture documents on the server, including repeated GETs for fallbacks. `browserPages` counts pages rendered in Chromium. `launches` comes from Spider's reports, the Playwright launch call or Crawlee's post-launch hook. The runner verifies the expected document and launch counts for Spider, including zero launches for successful HTTP validation.

Spider uses its shipped Node plan adapters, robots checks, request interception, and native CSS validation. Each reference driver reads the DOM directly. The static fixtures and intentionally small jobs emphasize browser startup and reuse. Network latency, real-world extraction quality, authenticated sites and large application bundles are outside this benchmark's scope.

See the separate [Crawl4AI experiment](crawl4ai.md) for its content checks on these small fixtures.
