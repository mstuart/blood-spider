# Evaluate Spider 0.12

Choose a test that matches the work you plan to do. A fast title query tells you little about article accuracy, JavaScript rendering or crawl throughput. The [raw samples](results/) come from local release-mode builds on a shared Linux host. They include process startup unless the individual protocol says otherwise. Timing variation on this host can exceed the difference between Spider versions.

| Question | Evidence | How to repeat it |
| --- | --- | --- |
| How quickly can I read one field from many saved pages? | [10,000 titles](results/field.json) | [Run the title test](#extract-10000-titles) |
| Will I miss a passage or include unwanted text? | [1,018 articles in 28 languages](results/languages.json) | [Read the labels and scores](multilingual.md) |
| Can I store a million URLs and deduplicate repeated submissions? | [Queue loading, status, leases and memory](results/million.json) | [Load the queue](#load-the-queue) |
| How much time and memory does an HTTP or HTTPS crawl take? | [Python and Spider](results/peer.json) | [Run the asynchronous Python comparison](peer.md) |
| What happens after an interruption? | [Two versions, two transports and four interruptions](results/network.json) | [Run the transport test](network.md) |
| Can I skip unnecessary browser launches? | [Six-page jobs with Crawlee, Playwright and Spider](results/browser.json) | [Run the rendering test](../browser/) |
| What if a selector still works but returns the wrong value? | [Rail platform changes](../departures.json) and [column permutations](../columns.py) | [Repeat the drift checks](#check-for-silent-errors) |

These are project-run measurements. The title sample is new to this comparison. Spider and Trafilatura have both used the article pages in development. The local server and browser jobs use generated fixtures. They cannot establish which scraper performs best on the open web.

## Read the results

| Reader | Median seconds for 10,000 titles | Maximum child RSS in KiB |
| --- | ---: | ---: |
| Spider 0.11.0 | 0.566 | 13,440 |
| Spider 0.12.0 | 0.568 | 13,440 |
| Selectolax 1.0.2 | 2.419 | 22,192 |
| Rust scraper 0.23.1 | 3.062 | 13,440 |
| lxml 6.2.1 | 3.907 | 29,044 |
| goquery 1.14.0 | 4.124 | 17,080 |
| Scrapling 0.5.4 | 4.409 | 37,008 |
| Scrapy 2.20.0 | 5.177 | 62,192 |
| Colly 2.3.0 | 5.653 | 28,644 |
| Cheerio 1.2.0 | 12.904 | 289,876 |

Every reader returned all 10,000 labels in each round. The 0.11 and 0.12 times overlap. This workload gives no evidence that the update improves title extraction speed.

| Client | HTTP pages/s | HTTPS pages/s | HTTP / HTTPS peak RSS in MiB |
| --- | ---: | ---: | ---: |
| Spider 0.11 | 1,331 | 908 | 5.4 / 14.1 |
| Spider 0.12 | 1,306 | 746 | 8.2 / 16.5 |
| aiohttp and lxml | 993 | 944 | 30.2 / 32.3 |

The table uses [three trials per client and transport](results/peer.json). Memory is the median sampled process sum including the TLS helper. The Python client led on HTTPS and used more memory. In the [separate two-version run](results/network.json), 0.12 reached 1,002 HTTP and 989 HTTPS pages/s. The change in absolute rates between runs is large. All four interrupted crawls resumed from the saved journal and replayed offline without another request.

In a [nine-round repeat](results/repeat-peer.json), Spider 0.12 reached 997 HTTP and 1,132 HTTPS pages/s. Spider 0.11 reached 1,172 and 1,109. The Python client reached 1,018 and 1,019. The ranking changed on both transports. Python scheduled visits faster on both when measured from the first to the last request arrival, excluding startup and the last responses. Rerun [the same command](peer.md) with `--rounds 9` for the longer comparison.

## Extract 10,000 titles

We selected documents from the [Rust 1.85.1 documentation archive](https://static.rust-lang.org/dist/2025-03-18/rust-docs-1.85.1-x86_64-unknown-linux-gnu.tar.xz). The [preparation script](prepare.py) checks the archive digest, keeps HTML documents between 1 KiB and 512 KiB with one nonempty title and skips redirects and duplicate titles. It uses Python's standard HTML parser for labels and selects the 10,000 lowest path hashes from 29,457 candidates. The [input manifest](results/input.json) gives the distribution. The core library supplies 8,170 pages, many with similar markup.

One fresh process per trial reads a 107 MB JSON Lines stream of HTML, parses the documents, selects `title` and writes one JSON result per line. The runner compares each value with its label after timing. It rotates the order over three rounds. An engine that returns too few or too many lines fails the run. Colly uses an in-memory HTTP transport. Scrapy and Scrapling use their selector interfaces. The test excludes actual HTTP and browser work. Linux `ru_maxrss` records the peak of the child process and can reflect memory inherited from the launcher.

Use Linux, Python 3.12, Node.js 24, Go 1.27.5, Rust 1.85.1 and a [built Spider](../../docs/pages/start.md). Download the archive and run these commands from the checkout. The preparation step keeps eligible documents in memory. Allow several GiB of RAM.

```sh
work=$(mktemp -d)
curl -fL https://static.rust-lang.org/dist/2025-03-18/rust-docs-1.85.1-x86_64-unknown-linux-gnu.tar.xz \
  -o "$work/rust-docs.tar.xz"
python3 benchmarks/field/prepare.py "$work/rust-docs.tar.xz" "$work/input"
python3 benchmarks/field/run.py "$work/input" --spider ./spider
```

For all engines, set `OLD` to a trusted 0.11.0 executable. The Go and Rust source directories include their dependency locks. The node worker uses Cheerio 1.2.0 from the parent package.

```sh
python3 -m venv "$work/python"
py="$work/python/bin/python"
"$py" -m pip install 'Scrapling==0.5.4' 'Scrapy==2.20.0' \
  'lxml==6.2.1' 'cssselect==1.6.0' 'selectolax==1.0.2'
npm ci --prefix benchmarks --ignore-scripts
(cd benchmarks/field/golang && go build -o "$work/field-goquery" ./goquery &&
  go build -o "$work/field-colly" ./colly)
cargo build --release --locked --manifest-path benchmarks/field/rust/Cargo.toml \
  --target-dir "$work/target"
cp "$work/target/release/field-rust" "$work/field-rust"
"$py" benchmarks/field/run.py "$work/input" --spider ./spider --baseline "$OLD" \
  --workers "$work" --rounds 3 > "$work/field.json"
```

## Load the queue

```sh
python3 benchmarks/field/frontier.py --spider ./spider --urls 1000000
python3 scripts/frontier.py ./spider
```

The first command adds a million distinct URLs across 100 origins and 100,000 fragment variants. It checks the exact pending count, leases 48 URLs across three origins, counts distinct URLs in SQLite and runs `PRAGMA quick_check`. The timer covers import, including process startup. Seed generation and the later integrity checks have separate costs. Allow 350 MiB of temporary storage. This workload makes no HTTP requests.

The second command uses loopback HTTP and separate processes. It checks simultaneous readers, writers and completions, expired leases, killed workers, interrupted imports, redirect deduplication, overlapping links and a batch containing a success, a blocked URL and a partial response.

## Crawl from a shared queue

```sh
python3 -B benchmarks/field/work.py --spider ./spider
```

This additional [integration run](results/work.json) launched four native workers against a single coordinator. Four loopback sites each linked to 249 other pages, a duplicate and a blocked path. The test polled status during the crawl and checked each requested path and exported heading. All 1,000 pages appeared once. Peak concurrency reached four on every origin. Spider fetched robots rules for each batch, 64 times per origin.

This single run took 5.10 seconds for worker startup, fetching, database commits and status polling. Seed import, export and validation fall outside the timer. It uses the durable frontier and a different workload from the single-origin `crawl` timing table.

## Check for silent errors

```sh
python3 scripts/mutations.py ./spider
python3 benchmarks/columns.py ./spider --check
python3 benchmarks/check_extraction.py ./spider
```

The checks distinguish a withheld value from a confident wrong value. The [departure cases](../real_spider/departures.md) test reused selectors and competing labels. The [column test](../columns.py) changes values while rearranging the table.

## Verify the archived results

```sh
python3 -I -B benchmarks/field/verify.py
python3 -I -B benchmarks/field/multilingual.py --verify benchmarks/field/results/languages.json
```

These checks run offline. They verify completeness, recompute summaries and check invariants. Run each workload separately to measure your own hardware.
