# Which mixed pages did the focus reader handle well?

On **253 pages from 240 screened sites**, Spider 0.66 scored higher on forums and services. Trafilatura 2.4.0 scored higher on documentation and product pages. For a product import, [check the offer against the displayed price](../../../docs/agents.md#check-a-product-offer) before trusting a summary.

**The overall word F1 result is inconclusive.** With equal weight per site, Spider led by 0.0013. The paired 95% interval ran from −0.0256 to +0.0285. With equal weight per page, Trafilatura led by 0.0042. Spider scored higher on four-token F1 under both weightings.

## Check Spider 0.67 on the same pages

We used the first run to investigate missing text and extra menus. The [0.67 results](../../regions/READERS67.md) measure development progress. Keep the original records and code unchanged. The separate [development replay](development.py) checks the original plan, input hashes, reader outputs, status counts, and timing passes. It stores only changed Spider rows, measurements, and aggregate scores.

From the repository root, verify the saved report with Python 3.12. You can run this step offline without either executable or the corpus.

```sh
d=benchmarks/wcxb/mixed_sites
python3 -IBS "$d/test_development.py"
python3 -IBS "$d/development.py" --verify "$d/development.json"
```

To measure a local build on Linux, use the pinned environment and WCXB checkout below. Set `CPU` to an available logical CPU. Choose a new path outside the checkout for the report. Replace `--measure` with `--replay` and pass that report to check the same binary again. Elapsed time and retained memory can vary.

```sh
taskset -c "$CPU" "$py" -B "$d/development.py" --spider ./spider \
  --wcxb "$work/wcxb" --measure "$work/development.json"
```

## Compare by page type

The [protocol](PROTOCOL.md) specified equal weight per site. Word F1 rewards matching the reference words and penalizes omissions and additions. Four-token F1 also checks whether consecutive words stayed together. Higher is better.

| Page type | Pages | Sites | Spider word F1 | Trafilatura word F1 | Spider four-token F1 | Trafilatura four-token F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Documentation | 35 | 30 | 0.8686 | 0.9224 | 0.8377 | 0.8860 |
| Forum | 54 | 53 | 0.7476 | 0.7197 | 0.6945 | 0.6496 |
| Product | 24 | 23 | 0.5897 | 0.7184 | 0.5397 | 0.6574 |
| Service | 140 | 135 | 0.8114 | 0.7885 | 0.7635 | 0.7355 |
| **All sites** | **253** | **240** | **0.7846** | **0.7833** | **0.7375** | **0.7280** |
| All pages weighted equally | 253 | 240 | 0.7835 | 0.7877 | 0.7368 | 0.7330 |

A site can contribute to several types. We average its pages before computing the overall site mean. We resampled sites 10,000 times to estimate the interval for the difference. The individual categories are small, especially products.

Spider won 117 pages, lost 133, and tied on three by word F1. It lost 17 of 24 product pages. One documentation page yielded no text for Spider and scored zero. Trafilatura returned text throughout. Neither reader reported an extraction error. The [report](results.json) preserves the individual counts, statuses and output hashes.

## How did we choose the sites?

We committed the [selection rules](https://github.com/mstuart/blood-spider/commit/6d40a67a3a04f7be07d6375cf8a0e50cbcb9e8a1) before screening. The 458 candidates came from the WCXB development split after removing ambiguous IDs, articles, listings, and collections. We checked the candidates against one another and 14,572 other records. The [manifest](manifest.json) lists all 205 exclusions. Site overlap affected 171 candidates, 29 had low reference support and two exceeded the common input limit. Reasons can overlap.

We [froze the sample and programs](https://github.com/mstuart/blood-spider/commit/f83ad6fe92a8d0f1d000f98310e587af60bcfa24) before the first reader run. This comparison covers screened sites in a collection previously used for development. Similar templates, missing URLs, and prior use by other systems can escape detection. Keep it separate from the [known WebMainBench and article results](../../regions/READERS66.md). Future tuning on these pages makes them development checks.

WCXB © 2026 [Murrough Foley](https://github.com/Murrough-Foley/web-content-extraction-benchmark/tree/c039d5ee9f5a3a984a0e167e63aacd04e76e78a9), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). We selected pages and derived scores from the original references. The labeling process used model assistance and human review.

## How much time and memory did the readers use?

Both readers produced Markdown from the same HTML. Spider used `batch markdown --focus --large-file`. Trafilatura excluded comments. We alternated the starting reader over four timed passes after warming both workers on every page. Both workers ran on the same logical CPU. We timed the request through the complete reply, excluding downloads, startup and scoring. Retained proportional set size (PSS) comes from Linux after each pass. Peak memory can be higher.

Spider finished first in all four passes. The median paired speedup was 22.9×. Spider processed 486.0 pages/s and retained 30.5 MiB. Trafilatura processed 21.6 pages/s and retained 85.0 MiB.

A [second run](repeat.json) matched every page count, status and output hash. Spider processed 452.0 pages/s against 21.1 for Trafilatura. The median paired speedup was 21.5×. Retained PSS was 30.4 MiB against 85.7 MiB. This checks repeatability on the same inputs.

## Verify the saved comparison

Use Python 3.12 from the repository root. These commands require only the standard library. They check the frozen inputs, measurements, and scores without reading the corpus. Verification cannot recreate timing or confirm that a recorded hash came from a particular worker.

```sh
d=benchmarks/wcxb/mixed_sites
python3 -IBS "$d/test_compare.py"
python3 -IBS "$d/compare.py" --manifest "$d/manifest.json" \
  --plan "$d/freeze.json" --verify "$d/results.json"
python3 -IBS "$d/compare.py" --manifest "$d/manifest.json" \
  --plan "$d/freeze.json" --verify "$d/repeat.json"
```

## Reproduce the selection

Use the [licensed inputs for the prior-site screen](../../technical/README.md#reproduce-the-selection). You need the historical archives, including the pinned bare WCXB repository. The three technical domains are excluded by name, so you can skip downloading those pages. Set the path variables as in the linked instructions. Keep raw pages and reader output outside the checkout. Use Linux with CPython 3.12.14.

```sh
python3.12 -m venv "$work/mixed-env"
py="$work/mixed-env/bin/python"
"$py" -m pip install -r benchmarks/articles/requirements.txt markdown-it-py==4.0.0 mdurl==0.1.2
```

Disconnect from the network before the audit. Run the following from the same directory.

```sh
"$py" -IB "$d/test_screen.py"
"$py" -IB "$d/screen.py" --ispras "$work/russian.json" \
  --publishers "$archive" --full "$work/regions.jsonl.gz" \
  --webmain "$work/webmain.jsonl" --archive "$work/waddle.tar.gz" \
  --wcxb "$work/wcxb" --articles "$articles" --snippets "$snippets" \
  --readability "$readability" --dragnet "$dragnet" --output "$work/manifest.json"
cmp "$work/manifest.json" "$d/manifest.json"
```

## Repeat the measurement

Use the exact Spider binary identified in [the frozen plan](freeze.json). A build with another digest will fail the check. Set `CPU` to a logical CPU available to both processes. Use a new output path for every measurement.

```sh
taskset -c "$CPU" "$py" -IB "$d/compare.py" --manifest "$d/manifest.json" \
  --plan "$d/freeze.json" --measure "$work/mixed.json" \
  --spider ./spider --wcxb "$work/wcxb"
python3 -IBS "$d/compare.py" --manifest "$d/manifest.json" \
  --plan "$d/freeze.json" --verify "$work/mixed.json"
```

Compare scores and status counts before comparing speed. Linux divides shared memory among the processes using it. Other jobs can affect both elapsed time and reported memory.
