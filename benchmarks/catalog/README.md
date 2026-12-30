# Extract 40 album reviews from a saved catalog

All five libraries returned the same 200 values on every pass. Use the parse column to estimate the work per new page. Use the reuse column when you already have a parsed document and need another set of fields.

Each cell shows the median and 95th percentile in milliseconds for all five queries together.

| Library | Parse and query | Reuse the tree |
| --- | ---: | ---: |
| Blood Spider 0.9.0 | 0.1485 / 0.2123 | 0.0508 / 0.0977 |
| goquery 1.14.0 | 0.9268 / 2.0718 | 0.1851 / 0.3298 |
| lxml 6.2.1 | 1.2232 / 1.9767 | 0.5774 / 1.3931 |
| Scrapling 0.5.4 | 1.6244 / 2.8234 | 0.8149 / 1.4012 |
| Cheerio 1.2.0 | 4.5739 / 22.3246 | 0.9059 / 2.7017 |

The [raw measurements](spider-0.9.0.json) come from a shared Linux x86-64 host reporting an AMD EPYC 9V74. See the [earlier 0.7 comparison](results.json) for a separate run on the same fixture. Scheduling and garbage collection can affect individual samples. This is one page with regular cards and short strings. Differences here say little about other layouts, network requests, browser rendering, or recovery after a site changes.

## What the workers extract

The input is the 40,572-byte [Metal Review snapshot](https://github.com/PuerkitoBio/goquery/blob/v1.14.0/testdata/metalreview.html) from goquery's test suite. The runner checks its SHA-256 digest before starting any worker. Each worker reads the entire UTF-8 file, including the featured albums and navigation outside the target cards.

The workers run five independent descendant queries under `div.slider-item`. They collect the text of `strong`, `em`, and `div.score`, the `href` of `a`, and the `src` of `img`. Each target text element contains a single text node. Relative URLs, capitalization, duplicate artist names, and trailing zeros in scores all count. The [reference table](expected.tsv) lists the artist, album, score, review link, and cover link in page order. We transcribed the labels from the HTML independently of the workers.

Each pass returns five ordered lists of strings. The runner checks every position, including warmups. A missing value can put subsequent positions in that column out of alignment. Extra values also fail the pass. The report stores each distinct output once. Within each run, `output_ids[i]` indexes the output for `ns[i]`. On a mismatch the runner saves the values and field differences, omits timing summaries for the affected library and mode, and exits with an error.

## How the timers work

Each batch starts one fresh process per library and mode in a shuffled order with seed 417. Each process performs 20 warmups and 20 measured passes. The median and nearest-rank 95th percentile use 100 measurements across five batches per library and mode.

- **Parse and query** starts with an in-memory HTML string. Each pass parses the page once and extracts all five columns.
- **Reuse the tree** parses once before the warmups. Each pass reruns the same five queries and collects the strings.

The timers exclude process startup, file reads, JSON encoding, and output checks. [Blood Spider](worker.blood) uses `Document.parse` and `Document.css`. [Scrapling](worker.py) uses `Selector.css` and `getall`. The [lxml worker](worker.py) precompiles CSS selectors and the [goquery worker](worker.go) precompiles Cascadia matchers before timing. [Cheerio](worker.mjs) uses its default parser. Other selector compilation and caching follow each library's defaults.

## Check the report offline

From the repository root, run the following command with Python 3.12. It uses only the standard library. It checks the recorded input identity, reference table hash, worker order, pass counts, output values, and timing summaries. It doesn't rebuild the workers or require a local copy of Metal Review.

```sh
python3 -I -B benchmarks/catalog/run.py --verify benchmarks/catalog/spider-0.9.0.json
```

## Run the comparison

For the reported versions, use Spider 0.9.0, Blood 0.0.27, Clang 19, Git, Python 3.12, Go 1.27.5, and Node.js 24 on Linux. The dependency installation and Blood build can require network access. The workers read only local HTML.

```sh
cd benchmarks
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
npm ci --ignore-scripts
go mod download
BLOOD_CC=clang python catalog/run.py --out local-catalog.json
python -I -B catalog/run.py --verify local-catalog.json
```

The runner builds the Blood worker in a temporary copy of the package with its locked dependencies. Add `--quick` to check all five libraries in both modes with two warmups and two measured passes per process. Use the full run for timing comparisons.
