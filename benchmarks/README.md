# Benchmark Blood Spider

Use the selector benchmark to estimate the cost of parsing a saved HTML page and reading a list of values. Use the loopback crawl to estimate the cost of a short CLI run that makes real HTTP requests. Both benchmarks verify every output before recording a result.

## Saved HTML

The table shows median milliseconds per document. Each warm cell includes 50 measured iterations. The last column includes five fresh processes. The [raw results](results.json) include all nanosecond samples, p95, input hashes, byte counts and runtime versions.

| Library | 30 titles | 1,000 titles | 1,000 URLs | 30 titles, fresh process |
| --- | ---: | ---: | ---: | ---: |
| Blood Spider 0.1.0 | 0.0143 | 0.5224 | 0.4934 | 2.0290 |
| goquery 1.14.0 | 0.1867 | 6.1365 | 5.5229 | 8.7893 |
| Scrapling 0.5.4 | 0.3104 | 9.5491 | 9.0714 | 166.8912 |
| lxml 6.2.1 | 0.3122 | 10.8348 | 6.5944 | 77.0088 |
| Cheerio 1.2.0 | 1.4921 | 45.6343 | 30.2254 | 279.6405 |
| Beautiful Soup 4.15.0 with lxml | 2.0673 | 76.3619 | 62.3223 | 232.0622 |

[run.py](run.py) builds an HTML catalog containing accented text, HTML entities, repeated cards and a decoy link outside the catalog. Every worker reads identical UTF-8 input. For each iteration it parses the document, evaluates `article.product a.title` and collects the link text or decoded `href` strings in document order. The fixture uses a single text node in each link to avoid differences in how libraries process nested markup.

The Blood worker uses `spider.select_values` with bsoup 0.3.3. The Python drivers use `Selector.css`, `BeautifulSoup.select` and `lxml.html.cssselect`. JavaScript uses Cheerio's default parser. Go uses goquery. All parsers use their normal library settings. Each can cache query compilation as its API allows. No worker reuses a parsed tree.

The warm timer starts after reading the input and stops before encoding JSON. The harness shuffles engine order with a fixed seed for five batches. Each batch starts a fresh worker, discards five warmups and keeps ten samples. The runner checks the ordered array from **every** iteration, including warmups. The p95 uses the nearest rank. Fresh-process timings include interpreter startup, imports, file I/O, one extraction, JSON serialization and process exit. The parent validates after stopping the timer. These are warm filesystem caches.

## Local HTTP crawl

| Stack | Median ms per crawl |
| --- | ---: |
| Go net/http + goquery | 35.367 |
| Python urllib + Scrapling | 210.427 |
| Blood Spider CLI + curl | 368.871 |
| Node fetch + Cheerio | 600.946 |

[crawl.py](crawl.py) serves a fixed, uncompressed site on an ephemeral loopback port. Each client reads the same permissive robots file, visits the index, discovers 24 pages and visits them sequentially. The server closes each connection. The test rejects any difference in the 26 request paths, their order or the 720 returned titles. After one discarded run per stack, it measures 11 fresh processes per stack in shuffled order. The [raw crawl data](crawl-results.json) includes every recorded time.

This is a comparison of complete example programs. Blood Spider runs `crawl --jobs 1 --delay-ms 0 --retries 0 --depth 1`, invokes curl for each request, enforces crawler policies and emits JSONL records with diagnostics. The [other clients](loopback/) use their language's HTTP library, check the known robots response and emit a JSON array of titles. The Python client uses Scrapling's parser with urllib. It does not run Scrapling's spider scheduler. Process startup and output costs count in this experiment.

## Limits

These measurements came from one shared Linux x86-64 host reporting an AMD EPYC 9V74, Blood 0.0.27, Go 1.27.5, CPython 3.12.14 and Node.js 24.22.3. Host contention produced long outliers. For example, the p95 for 1,000 titles with Beautiful Soup was 473.49 ms. Treat small differences cautiously. Network latency, persistent connections, browser rendering, selector complexity, malformed HTML, adaptive checks, session reuse and parallel workloads can change the rankings.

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
