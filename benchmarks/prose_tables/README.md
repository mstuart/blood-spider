# Does each reading stay with its row?

Run [the ferry example](../../docs/query.md#keep-a-table-in-a-story) if you need to keep the labels, links and numbers in a saved article. A word count can look right even when two readings have traded places.

## What each reader kept

[Seven generated HTML pages](run.py) test five data tables and two sections that should stay out of the article. Each reader gets the same input. The two Spider builds use `batch prose --markdown --large-file`. Trafilatura 2.4.0 returns Markdown without comments. Its second configuration enables `include_links`.

The [quality report](table50.json) records each output digest and its scores. This table counts exact data rows, excluding the header. A match requires the original row position, distinct cells, text, link labels and destinations after rendering the Markdown. We check the header and the total number of rows separately.

| Data rows | Spider 0.49 | Spider 0.50 | Trafilatura | With links |
| --- | ---: | ---: | ---: | ---: |
| 76 linked stations | 0 | 76 | 0 | 76 |
| 4,842 rows of numbers | 0 | 4,842 | 4,842 | 4,842 |
| 2 rows between paragraphs | 0 | 2 | 2 | 2 |
| 2 rows in a rendered Markdown article | 2 | 2 | 0 | 0 |
| 11 rows with explicit table roles | 0 | 11 | 11 | 11 |

Spider 0.50 preserved all five tables, including the headers. Default Trafilatura kept every station name and reading in order but dropped the 76 links. Both Trafilatura modes omitted the rendered Markdown article. All four readers excluded the navigation table. Both Spider builds excluded the preview. Both Trafilatura modes included 48 extra words from it.

These examples are regression tests. A real preview can contain the file a reader wants. [Compare the results on 388 development pages](../reader_throughput/#what-did-article-tables-change) before choosing a reader.

## What did the extra output cost?

The [timing report](timings50.json) measures milliseconds per page. Each reader sees each page once before measurement and eight times during measurement. The runner rotates reader order and alternates which page comes first. It checks every output against the quality report outside the timed call.

| Median milliseconds | Spider 0.49 | Spider 0.50 | Trafilatura | With links |
| --- | ---: | ---: | ---: | ---: |
| 77 × 2 with linked stations | 0.555 | 0.848 | 9.985 | 8.484 |
| 4,843 × 4 with numbers | 7.230 | 23.396 | 655.559 | 811.647 |

Spider 0.49 left out both tables. The numbers include sending HTML to a warm Spider worker and receiving its Markdown. Trafilatura runs in the same Python process as the timer. All four readers share one logical CPU. These times exclude network requests, startup, file reads and scoring. Use the linked configuration for a comparison with the same required output on both pages.

## Check the measurements

From the repository root, verify report integrity, fixture identities and derived figures with Python 3.11 or later.

```sh
g=benchmarks/prose_tables
python3 -IBS "$g/test.py"
python3 -IBS "$g/test_timing.py"
python3 -IBS "$g/run.py" --verify "$g/table50.json"
python3 -IBS "$g/timing.py" --quality "$g/table50.json" --verify "$g/timings50.json"
```

Verification recalculates the medians and checks the published 0.50 report digest, including its original Python client and runner hashes. Fresh measurements record the current files. Verification does not run the extractors. To exercise the Markdown parser and generate a fresh report, use a virtual environment with the [reader benchmark dependencies](../reader_throughput/#repeat-or-check-a-run). Set `py` to its Python executable. Use two local builds and unused output paths.

```sh
"$py" -IB "$g/test.py"
"$py" -IB "$g/run.py" --before ./spider-0.49 --after ./spider-0.50 --measure quality.json
"$py" -IB "$g/run.py" --before ./spider-0.49 --after ./spider-0.50 --replay quality.json
"$py" -IB "$g/timing.py" --before ./spider-0.49 --after ./spider-0.50 \
  --quality quality.json --measure times.json
```

The replay compares all four outputs with the measurements, including both Spider binary hashes. Timing checks the same binary and output digests. For a single-CPU comparison on Linux, prefix the timing command with `taskset -c N` using an allowed CPU number.
