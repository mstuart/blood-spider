# Benchmark Blood Spider

Start with the [0.3.0 comparison against Scrapling’s Spider scheduler](real_spider/). It measures both HTTP and HTTPS, including a fresh process per run, connection counts and the time between the first and last requests reaching the server. The saved HTML and connection-per-request comparisons below use the same 0.3.0 sources.

## Extraction accuracy

These offline tests run `extract --baseline … --recover-at 75`. They score the exported values, including correct direct matches. A wrong export is a value that differs from the known answer or a value supplied where no unique answer exists. Withholding an answer means Spider left the value empty for review. A rejected field had no unique answer and Spider correctly left it empty.

| Fixture | Reader | Correct | Wrong | Valid withheld | Correctly rejected |
| --- | --- | ---: | ---: | ---: | ---: |
| [24 price changes](../scripts/mutations.py) | 0.2.0 | 5 | 8 | 7 | 4 |
| 24 price changes | 0.3.0 | 10 | 0 | 3 | 11 |
| [Catalog, no witnesses](catalog_drift.py) | 0.2.0 | 63 | 15 | 27 | 39 |
| Catalog, no witnesses | 0.3.0 | 87 | 0 | 9 | 48 |
| Catalog, with witnesses | 0.2.0 | 63 | 9 | 33 | 39 |
| Catalog, with witnesses | 0.3.0 | 87 | 0 | 9 | 48 |
| [Event schedules](schedules.py) | 0.2.0 | 6 | 3 | 7 | 0 |
| Event schedules | 0.3.0 | 4 | 0 | 12 | 0 |

Each catalog run checks 16 pages with three products and three fields each. The same fixtures run twice, with and without witnesses. The first 0.3 prototype accepted all nine obsolete values when only their labels changed. These cases informed the new [label and marker checks](../docs/adaptive.md). The price and catalog suites now serve as regression tests.

See the [per-page schedule comparison with Scrapling](real_spider/schedules.md) for all 16 results. With adaptive CSS, Scrapling returned six correct and six wrong times and left four empty. All six wrong times came from direct selector hits.

The event schedules were held out from development. All 16 pages contain a valid talk start time. This test uses an attribute selector without a witness. Spider 0.3 withheld all three previously wrong exports, plus two previously correct results. If missing results are expensive, record stable identifiers and measure coverage on your own representative fixtures. These are small synthetic tests. They cannot establish an error rate on other sites.

To reproduce the comparison, extract the [0.2.0 binary](https://github.com/mstuart/blood-spider/releases/tag/v0.2.0) separately as `./spider-0.2.0` and run these commands from the project root with Python 3.10 or newer.

```sh
python3 scripts/mutations.py ./spider --before ./spider-0.2.0 --verbose
python3 benchmarks/catalog_drift.py --details ./spider-0.2.0 ./spider
python3 benchmarks/schedules.py ./spider-0.2.0 ./spider
```

## Saved HTML

The table shows median milliseconds per document. Each warm cell includes 50 measured iterations. The last column includes five fresh processes. The [raw results](results.json) include all nanosecond samples, p95, input hashes, byte counts and runtime versions.

| Library | 30 titles | 1,000 titles | 1,000 URLs | 30 titles, fresh process |
| --- | ---: | ---: | ---: | ---: |
| Blood Spider 0.3.0 | 0.0252 | 0.3654 | 0.3699 | 1.5303 |
| goquery 1.14.0 | 0.1684 | 3.7588 | 3.7077 | 5.9062 |
| Scrapling 0.5.4 | 0.2309 | 7.0062 | 7.1315 | 157.0594 |
| lxml 6.2.1 | 0.2774 | 7.0095 | 5.8574 | 85.6176 |
| Cheerio 1.2.0 | 1.4791 | 22.4600 | 22.4734 | 267.0642 |
| Beautiful Soup 4.15.0 with lxml | 1.8979 | 50.9378 | 58.5142 | 165.0214 |

[run.py](run.py) builds an HTML catalog containing accented text, HTML entities, repeated cards and a decoy link outside the catalog. Every worker reads identical UTF-8 input. For each iteration it parses the document, evaluates `article.product a.title` and collects the link text or decoded `href` strings in document order. The fixture uses a single text node in each link to avoid differences in how libraries process nested markup.

The Blood worker uses `spider.select_values` with bsoup 0.3.3. The Python drivers use `Selector.css`, `BeautifulSoup.select` and `lxml.html.cssselect`. JavaScript uses Cheerio's default parser. Go uses goquery. All parsers use their normal library settings. Each can cache query compilation as its API allows. No worker reuses a parsed tree.

The warm timer starts after reading the input and stops before encoding JSON. The harness shuffles engine order with a fixed seed for five batches. Each batch starts a fresh worker, discards five warmups and keeps ten samples. The runner checks the ordered array from **every** iteration, including warmups. The p95 uses the nearest rank. Fresh-process timings include interpreter startup, imports, file I/O, one extraction, JSON serialization and process exit. The parent validates after stopping the timer. These are warm filesystem caches.

## Local HTTP crawl

| Stack | Median ms per crawl |
| --- | ---: |
| Blood Spider CLI | 18.165 |
| net/http + goquery | 27.009 |
| urllib + Scrapling | 173.425 |
| fetch + Cheerio | 377.295 |

[crawl.py](crawl.py) serves a fixed, uncompressed site on an ephemeral loopback port. Each client reads the same permissive robots file, visits the index, discovers 24 pages and visits them sequentially. The server closes each connection. The test rejects any difference in the 26 request paths, their order or the 720 returned titles. After one discarded run per stack, it measures 11 fresh processes per stack in shuffled order. The [raw crawl data](crawl-results.json) includes every recorded time.

This is a comparison of complete example programs. Blood Spider runs `crawl --jobs 1 --delay-ms 0 --retries 0 --depth 1`, uses the native reactor for plain HTTP, enforces crawler policies and emits JSONL records with diagnostics. The [other clients](loopback/) use their language's HTTP library, check the known robots response and emit a JSON array of titles. The Python client uses Scrapling's parser with urllib. It does not run Scrapling's spider scheduler. Process startup and output costs count in this experiment.

## Compare releases

The [0.1.0](baselines/v0.1.0/) and [0.2.0](baselines/v0.2.0/) samples used the same fixture definitions. From 0.1 to 0.2 the HTTP client changed. The crawl median fell from 368.871 to 16.755 ms after the move to native HTTP. The 1,000-title median fell from 0.5224 to 0.3494 ms. On 0.3.0 the respective medians were 18.165 and 0.3654 ms. Separate runs on a shared machine can vary substantially, even with identical code. Treat these figures as observations about the three runs. They cannot isolate the contribution of a single change.

The server deliberately closes connections for comparability. A [separate network test](../scripts/network.py) checks reuse across the robots request, redirect and destination on a keep-alive server with curl absent. For each push and pull request, [the CI performance check](regression.py) repeats the two large selector cases and the crawl. It fails if a median exceeds both three times its checked-in reference and a floor of 1.5 ms for a selector or 100 ms for a crawl. This accommodates scheduling noise on hosted runners.

## Limits

These measurements came from one shared Linux x86-64 host reporting an AMD EPYC 9V74, Blood 0.0.27, Go 1.27.5, CPython 3.12.14 and Node.js 24.22.3. Host contention produced long outliers. For example, the p95 for 1,000 titles with Blood Spider was 0.8409 ms. Treat small differences cautiously. Network latency, persistent connections, browser rendering, selector complexity, malformed HTML, adaptive checks, session reuse and parallel workloads can change the rankings.

## Reproduce the measurements

Install Blood 0.0.27, Clang 16 or newer, Git, Python 3.12, Node.js 24, Go 1.27.5 and curl 8.4 or newer. Run from the repository root on Linux. The Python and Go dependencies are only for benchmarking. Fetching dependencies requires internet access. The measured workloads use local data and loopback only.

```sh
blood pkg fetch
BLOOD_CC=clang blood build --release --frozen -o spider
cd benchmarks
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
npm ci --ignore-scripts
go mod download
BLOOD_CC=clang python run.py --out local-results.json
python crawl.py --out local-crawl.json
```

`python run.py --quick` validates outputs with fewer repetitions. The runner builds the native worker in a temporary copy of the package, replacing the CLI entry point while preserving dependency versions. Keep raw results with your report and record whether the host was under load.
