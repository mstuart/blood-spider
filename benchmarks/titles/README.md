# Read titles and recover prices on saved pages

Spider 0.20.0 had the lowest median time for extracting one title from each of 10,000 documents. The custom lxml reader took less time for the second task, finding prices after labels and table columns moved. Both tests used saved HTML. Neither includes downloading pages or running JavaScript.

## Extract one title per page

Each reader processed the same 107 MB JSON Lines stream from the [Rust documentation sample](../field/README.md#extract-10000-titles). Every reader returned the expected title on all 10,000 pages in each of three runs. The timer includes process startup, parsing, selection and writing the output. The runner rotates the starting engine each round, then checks every answer outside the timer.

| Reader | Median seconds | Highest child RSS in KiB |
| --- | ---: | ---: |
| Spider 0.20.0 | 0.667 | 13,440 |
| Spider 0.19.0 | 0.719 | 13,440 |
| Selectolax 1.0.2 | 2.532 | 22,172 |
| Rust scraper 0.23.1 | 3.898 | 13,440 |
| lxml 6.2.1 | 3.945 | 29,604 |
| Scrapling 0.5.4 | 4.355 | 39,220 |
| goquery 1.14.0 | 4.362 | 18,980 |
| Scrapy 2.20.0 | 5.440 | 61,840 |
| Colly 2.3.0 | 7.071 | 26,784 |
| Cheerio 1.2.0 | 12.952 | 288,608 |

The [30 timed samples](titles.json) come from a shared Linux x86-64 machine with a four-CPU quota. Its cgroup recorded two throttling events totaling 42,221 microseconds over the entire run. The measurements do not attribute those events to individual processes. The ranges for the two Spider versions overlap. Three runs provide little evidence about small differences. The launcher can affect the child RSS figures, so equal peaks do not establish equal memory use.

## Recover prices when labels move

The [price comparison](../checked/README.md) covers 32 synthetic pages with 294 expected decisions. Both versions returned the same prices and field statuses. Spider in recovery mode and the custom lxml reader both returned 222 correct values, withheld 72 unavailable values and published zero wrong prices. A schema without any saved labels returned 216 wrong prices.

| Run | Batch schema | Batch strict | Batch recovery | Custom lxml |
| --- | ---: | ---: | ---: | ---: |
| [0.19.0](prices-0.19.json) | 7.60 ms | 9.75 ms | 8.31 ms | 3.51 ms |
| [0.20.0](prices.json) | 6.08 ms | 6.77 ms | 6.45 ms | 3.00 ms |

These are medians of seven rounds after warmup. Each Spider batch starts a process. The lxml reader runs inside the benchmark process with precompiled XPath and knows the page structures and expected labels. Its time changed between runs even though the code stayed the same. Use the measurements to judge the cost of each workflow. They cannot isolate the effect of a single code change.

## Repeat the measurements

Run the [10,000-title setup](../field/README.md#extract-10000-titles) with local release builds of Spider 0.20.0 and 0.19.0. Use the same dependency versions and worker builds listed there. Set `OLD` to the path of the 0.19.0 executable. The title run used Python 3.12.14, Node.js 24.22.3 and lxml 6.2.1. The separate price comparison pins lxml 6.1.1 to match its earlier measurements.

```sh
"$py" benchmarks/field/run.py "$work/input" --spider ./spider --baseline "$OLD" \
  --workers "$work" --rounds 3 > "$work/titles.json"
python3.12 -m venv "$work/prices-env"
prices="$work/prices-env/bin/python"
"$prices" -m pip install lxml==6.1.1
"$prices" -I -B benchmarks/checked/run.py --spider "$OLD" > "$work/prices-0.19.json"
"$prices" -I -B benchmarks/checked/run.py --spider ./spider > "$work/prices.json"
```

To check the archived counts, output hashes and timing summaries without installing readers or downloading pages, run `python3 -I -B benchmarks/titles/verify.py` from the repository root. Replaying the readers requires the setup above.
