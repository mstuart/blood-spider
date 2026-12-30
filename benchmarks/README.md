# Benchmark Blood Spider

Use the selector benchmark to estimate the cost of parsing a saved HTML page and reading a list of values. Use the loopback crawl to estimate the cost of a short CLI run that makes real HTTP requests. Both benchmarks verify every output before recording a result.

## Saved HTML

The table shows median milliseconds per document. Each warm cell includes 50 measured iterations. The last column includes five fresh processes. The [raw results](results.json) include all nanosecond samples, p95, input hashes, byte counts and runtime versions.

| Library | 30 titles | 1,000 titles | 1,000 URLs | 30 titles, fresh process |
| --- | ---: | ---: | ---: | ---: |
| Blood Spider 0.2.0 | 0.0163 | 0.3494 | 0.4170 | 1.5015 |
| goquery 1.14.0 | 0.1566 | 4.1389 | 4.3240 | 5.2083 |
| Scrapling 0.5.4 | 0.2747 | 6.9634 | 6.6006 | 140.5781 |
| lxml 6.2.1 | 0.3512 | 7.7521 | 5.6003 | 60.7000 |
| Cheerio 1.2.0 | 1.5716 | 24.6963 | 23.0158 | 268.2155 |
| Beautiful Soup 4.15.0 with lxml | 1.8704 | 52.3580 | 53.0948 | 159.4409 |

[run.py](run.py) builds an HTML catalog containing accented text, HTML entities, repeated cards and a decoy link outside the catalog. Every worker reads identical UTF-8 input. For each iteration it parses the document, evaluates `article.product a.title` and collects the link text or decoded `href` strings in document order. The fixture uses a single text node in each link to avoid differences in how libraries process nested markup.

The Blood worker uses `spider.select_values` with bsoup 0.3.3. The Python drivers use `Selector.css`, `BeautifulSoup.select` and `lxml.html.cssselect`. JavaScript uses Cheerio's default parser. Go uses goquery. All parsers use their normal library settings. Each can cache query compilation as its API allows. No worker reuses a parsed tree.

The warm timer starts after reading the input and stops before encoding JSON. The harness shuffles engine order with a fixed seed for five batches. Each batch starts a fresh worker, discards five warmups and keeps ten samples. The runner checks the ordered array from **every** iteration, including warmups. The p95 uses the nearest rank. Fresh-process timings include interpreter startup, imports, file I/O, one extraction, JSON serialization and process exit. The parent validates after stopping the timer. These are warm filesystem caches.

## Local HTTP crawl

| Stack | Median ms per crawl |
| --- | ---: |
| Blood Spider CLI | 16.755 |
| net/http + goquery | 26.451 |
| urllib + Scrapling | 197.000 |
| fetch + Cheerio | 396.722 |

[crawl.py](crawl.py) serves a fixed, uncompressed site on an ephemeral loopback port. Each client reads the same permissive robots file, visits the index, discovers 24 pages and visits them sequentially. The server closes each connection. The test rejects any difference in the 26 request paths, their order or the 720 returned titles. After one discarded run per stack, it measures 11 fresh processes per stack in shuffled order. The [raw crawl data](crawl-results.json) includes every recorded time.

This is a comparison of complete example programs. Blood Spider runs `crawl --jobs 1 --delay-ms 0 --retries 0 --depth 1`, uses the native reactor for plain HTTP, enforces crawler policies and emits JSONL records with diagnostics. The [other clients](loopback/) use their language's HTTP library, check the known robots response and emit a JSON array of titles. The Python client uses Scrapling's parser with urllib. It does not run Scrapling's spider scheduler. Process startup and output costs count in this experiment.

## Compare releases

The [v0.1.0 samples](baselines/v0.1.0/) used the same fixture definitions. The crawl median fell from 368.871 to 16.755 ms after the move to native HTTP. The 1,000-title median fell from 0.5224 to 0.3494 ms. Separate runs on a shared machine can vary substantially, even with identical code. Treat these figures as observations about the two runs. They cannot isolate the contribution of a single change.

The server deliberately closes connections for comparability. A [separate network test](../scripts/network.py) checks reuse across the robots request, redirect and destination on a keep-alive server with curl absent. For each push and pull request, [the CI performance check](regression.py) repeats the two large selector cases and the crawl. It fails if a median exceeds both three times its checked-in reference and a floor of 1.5 ms for a selector or 100 ms for a crawl. This accommodates scheduling noise on hosted runners.

## Limits

These measurements came from one shared Linux x86-64 host reporting an AMD EPYC 9V74, Blood 0.0.27, Go 1.27.5, CPython 3.12.14 and Node.js 24.22.3. Host contention produced long outliers. For example, the p95 for 1,000 titles with Blood Spider was 1.8043 ms. Treat small differences cautiously. Network latency, persistent connections, browser rendering, selector complexity, malformed HTML, adaptive checks, session reuse and parallel workloads can change the rankings.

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
