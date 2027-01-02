# Does the reader keep each fact with its label?

A class page says **Places left** and **3 of 8**. Losing the second line changes what you can tell someone who wants to attend. The [latest reader](https://github.com/mstuart/blood-spider/commit/cdbe942) keeps both. It still drops the booking link. [Read the link directly](../../docs/agents.md#check-availability-and-the-booking-label) when you need the action.

On previously measured pages, Spider led Trafilatura 2.4.0 on both F1 averages for all 775 articles together and for each mixed group. Trafilatura led on the 150-article subset and returned text on every WCXB article. It also won more individual mixed WCXB pages on word F1. The mixed WCXB intervals include zero. These comparisons cannot predict the winner on a new site.

## What did the first read reveal?

Two independent agents each wrote four fictional pages with references. Neither saw the reader code, examples or earlier scores. We [saved the first results](../local_pages/first_read/first.json) before reviewing any page. Spider won five pages, lost one and tied two on each measure. Four pages per group give little evidence about other sites. There was no new independent evaluation on real websites.

The [development rerun](../local_pages/first_read/revised.json) improved two pages.

- On [the clock story](../local_pages/first_read/story-01.html), the date and reporter moved from body text to metadata. Word F1 rose from 0.97619 to 1.00000 and four-token F1 from 0.97561 to 1.00000. The reference excludes the byline.
- On [the class page](../local_pages/first_read/place-class.html), Spider recovered a short term and its value after two longer facts. Word F1 rose from 0.95455 to 0.98343 and four-token F1 from 0.91765 to 0.98286. The reference includes the booking link.

Neither reader failed or returned an empty answer. The other six scores stayed the same. [Repeat the eight-page comparison](../local_pages/first_read/).

## What changed on older pages?

The [first build](https://github.com/mstuart/blood-spider/commit/3540476) kept an interrupted list of place names and read term and value pairs wrapped in separate divs. It matched both references on [four layout examples](../local_pages/layouts/manifest.json), including the two controls. Trafilatura matched both lamp instructions but kept an extra headline on both stories. The [before](../local_pages/layouts/before.json) and [after](../local_pages/layouts/after.json) scores are development checks.

Against the [previous reader](SUPPLEMENTS.md), the [first build](layouts.json) recovered 13 matching words and 29 matching four-token sequences on three WCXB articles. It added one extra word on one page. Each change improved both F1 scores. Retry changed the same three answers. All 355 WCXB mixed pages and all 5,593 WebMainBench answers stayed the same.

The [latest build](credits.json) changed none of the 6,723 WCXB and WebMainBench answers relative to the first build. The two improvements on new examples did not raise these larger averages. Spider beat Trafilatura on the group averages before this work. The earlier [directory and endnote results](SUPPLEMENTS.md) show the remaining tradeoffs.

Other checks overlap those measurements. Count a page only once when comparing readers.

- In [1,333 release inputs](release-layouts.json), two Readability entries with identical revised output became exact matches. Both had been missing ten reference sequences. The 181 articles and 1,018 snippet inputs held steady.
- The [additional regression checks](../reader70-candidate.json) changed one Dragnet development page, one of the 295 WCXB articles and one collection page in two modes. On the collection page, Spider recovered two words and added one extra word. Precision slipped from 0.79351 to 0.79325 as recall improved from 0.99653 to 0.99827. All 292 previously held-out Dragnet answers stayed the same.

## Compare the latest build with other readers

The [WCXB pages](../wcxb/) come from Murrough Foley’s Web Content Extraction Benchmark (CC BY 4.0). We also used OpenDataLab’s [WebMainBench](../regions/) (Apache 2.0). The 775 articles from 754 sites include the 330, 295 and 150 rows below. The 330 articles, 253 mixed pages and WebMainBench informed development. The other groups are regression checks.

We timed warm workers on Linux x86-64. Each comparison used one logical CPU, with other work running on the same host. We rotated worker order for six rounds on the articles and both WCXB mixed groups. We used four rounds for the separate 150-article and 128-page timings. Compare rates within a row. These runs exclude browser rendering, network latency and scoring.

Spider executable SHA-256 `3ed8dd1b168208bb8ce1854a74fdf0e10047199289305542ab10def57353b1dd`

### How accurate were the readers?

Each pair lists Spider first and Trafilatura 2.4.0 second. Each article has equal weight. Mixed pages use equal site weights. Wins, losses and ties count individual pages. Empty answers and errors score zero. Errors include timeouts. WebMainBench uses archived Trafilatura answers.

| Sample | Word F1 | Four-token F1 | Empty | Errors | Word wins / losses / ties | Four-token wins / losses / ties |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 775 articles | 0.95630 / 0.94757 | 0.94493 / 0.93404 | 5 / 0 | 0 / 0 | 355 / 283 / 137 | 354 / 286 / 135 |
| Same 775 with retry | 0.95886 / 0.94757 | 0.94747 / 0.93404 | 3 / 0 | 0 / 0 | 356 / 281 / 138 | 355 / 284 / 136 |
| 330 development articles | 0.95301 / 0.94126 | 0.94318 / 0.92906 | 4 / 0 | 0 / 0 | 145 / 132 / 53 | 143 / 133 / 54 |
| 295 comparison articles | 0.96049 / 0.94419 | 0.94605 / 0.92766 | 0 / 0 | 0 / 0 | 144 / 96 / 55 | 147 / 95 / 53 |
| 150 replay articles | 0.95528 / 0.96810 | 0.94658 / 0.95752 | 1 / 0 | 0 / 0 | 66 / 55 / 29 | 64 / 58 / 28 |
| 253 mixed development pages | 0.79972 / 0.78328 | 0.75306 / 0.72800 | 1 / 0 | 0 / 0 | 122 / 128 / 3 | 128 / 122 / 3 |
| 102 mixed transfer pages | 0.84601 / 0.81332 | 0.80275 / 0.77637 | 0 / 0 | 0 / 0 | 46 / 56 / 0 | 46 / 56 / 0 |
| 5,593 WebMainBench pages | 0.84664 / 0.81803 | 0.82363 / 0.79073 | 0 / 1 | 0 / 0 | 2,858 / 2,511 / 224 | 2,808 / 2,551 / 234 |

### How uncertain are the WCXB differences?

Paired 95% intervals show Spider minus Trafilatura. We resampled whole sites 10,000 times.

| Sample | Word F1 difference | Four-token F1 difference |
| --- | ---: | ---: |
| 775 articles | +0.00065 to +0.01629 | +0.00250 to +0.01890 |
| Same 775 with retry | +0.00431 to +0.01825 | +0.00598 to +0.02093 |
| 330 development articles | -0.00137 to +0.02462 | +0.00082 to +0.02736 |
| 295 comparison articles | +0.00714 to +0.02663 | +0.00800 to +0.03013 |
| 150 replay articles | -0.03662 to +0.00502 | -0.03506 to +0.00747 |
| 253 mixed development pages | -0.00784 to +0.04138 | -0.00061 to +0.05131 |
| 102 mixed transfer pages | -0.00324 to +0.07354 | -0.01018 to +0.06735 |

### How fast were the readers?

Both workers ran live. The peer is Trafilatura except in the last row. Warm throughput excludes startup and downloads. Memory is median proportional set size after a pass. Peak usage can be higher.

| Sample | Spider pages/s | Peer pages/s | Spider MiB | Peer MiB |
| --- | ---: | ---: | ---: | ---: |
| 775 articles | 645.3 | 32.3 | 16.0 | 51.7 |
| Same 775 with retry | 609.5 | 32.3 | 17.5 | 51.7 |
| 150 replay articles | 783.5 | 48.8 | 6.0 | 39.7 |
| 253 mixed development pages | 249.5 | 9.1 | 31.7 | 87.0 |
| 102 mixed transfer pages | 463.8 | 16.6 | 11.2 | 36.9 |
| 128 WebMainBench pages | 811.0 | 24.3 | 8.1 | 37.3 |
| 150 articles vs Go Readability | 764.0 | 97.0 | 11.4 | 12.7 |

### What did retry cost?

Retry recovered two additional stories among the 775. Median throughput fell from 645.3 to 609.5 articles/s and retained memory rose from 16.0 to 17.5 MiB. Three answers remained empty. Use [stream recovery](../../docs/articles.md#recover-a-story-split-across-saved-html) if you can inspect the resulting text.

The 150-page comparison kept three Spider workers and one Trafilatura worker open. When measured separately, the workers retained **11.4 MiB for Spider and 37.4 MiB for Trafilatura**. The table shows the smaller share of common memory assigned to each Spider worker when all four were running.

Go Readability 2.1.3 returned text on all 150 articles, with no errors. Spider returned 149. With each page weighted equally, Go scored 0.95436 word F1 and 0.94654 four-token F1. Spider scored 0.95528 and 0.94658. The word F1 interval against Go includes zero. Spider finished ahead in four of four timing pairs. Go retained less memory in an [earlier prose test](../regions/READERS70.md#where-did-go-readability-lead).

### How did Spider compare with 0.70?

In the six-round mixed comparison, the release processed 275.2 pages/s on 253 pages and 434.5 pages/s on 102. It retained 28.8 and 9.1 MiB respectively. The new build was slower on the larger group and faster on the smaller one. It retained more memory on both.

For a separate comparison, we ran all six orders of three warm workers twice. The figures below show the median of 12 paired elapsed-time ratios. A ratio above 1 means the newer reader took longer. We checked each page's output digest and status.

| Newer build and comparison | Time ratio on 253 pages | Faster rounds | Time ratio on 102 pages | Faster rounds |
| --- | ---: | ---: | ---: | ---: |
| [Listing build](layout_timing.json) vs 0.70 | 1.081 | 4/12 | 1.000 | 6/12 |
| Listing build vs previous reader | 0.995 | 6/12 | 0.984 | 7/12 |
| [Latest build](credit_timing.json) vs 0.70 | 0.983 | 8/12 | 1.002 | 6/12 |
| Latest build vs listing build | 0.997 | 7/12 | 1.046 | 5/12 |

The earlier repeat shared the host with other comparisons. We stopped other readers for the latest repeat. The latest build processed 464.3 and 686.3 pages/s against 456.8 and 686.3 for the release. The speed order on 253 pages changed, and the 102-page sample split evenly. There is no consistent speed gain over 0.70. Retained memory remained higher at **32.9 vs 30.1 MiB** and **11.3 vs 9.5 MiB**. The advantage over Trafilatura in the matched comparisons did not carry over to every comparison with Spider's own release.

## How did the other tools compare?

We also ran [five tasks](competition-credits.json) and a [100-page link batch](links-credits.json) on generated fixtures. Each time is the median for the whole task in milliseconds. Spider starts a CLI process. The Python packages run in memory. For the four product links, Spider also visits a local HTTP server while Scrapy extracts the destinations. That row measures different work.

| Task | Spider | Other tools | Correct answers |
| --- | --- | --- | --- |
| 1,000 titles in order | 4.40 ms for rows, 4.74 ms for values | Scrapling 0.5.4 took 7.39 ms and lxml 6.2.1 took 7.89 ms | All 1,000 in each mode |
| Four product links | 5.23 ms | Scrapy 2.20.0 took 0.37 ms | Both 4/4 |
| Links on 100 saved pages | 4.51 ms in one batch | Scrapy took 22.71 ms | Both 100/100 |
| Article metadata | 5.05 ms in one batch, 13.01 ms separately | Trafilatura took 5.31 ms | Spider 16/16, Trafilatura 14/16 |
| Sitemap cases | 2.30 ms | Scrapy took 7.87 ms | Both 7/7 |
| Tables in Markdown | 4.53 ms in one batch, 35.00 ms separately | markdownify 1.2.4 took 8.02 ms | Spider 12/12, markdownify 8/12 |

For many saved pages, [reuse a worker](../../examples/README.md#read-several-pages-with-one-worker). Startup can outweigh the extraction. The metadata order also changed across runs. In the [first build](competition-layouts.json), Trafilatura took 2.07 ms and Spider took 2.91 ms in a batch. Accuracy was unchanged. Spider finished the [earlier link batch](links-layouts.json) in 7.88 ms against Scrapy’s 54.39 ms.

## Verify the tables

Start in the repository root with Python 3.12. This command verifies all six [saved comparisons](credits.json) and prints Markdown. It needs no dataset, Spider installation or network access.

```sh
d=benchmarks/reader_examples
sha=3ed8dd1b168208bb8ce1854a74fdf0e10047199289305542ab10def57353b1dd
python3 -IBS "$d/paired.py" --build "$sha" --file "$d/credits.json" --markdown
```

For an agent, replace `--markdown` with `--json`. Wait for exit status 0. The verifier writes progress to stderr and withholds the tables until all checks pass. Read `summaries.articles.pooled` for the 775 articles and `mixed_intervals.transfer` for the smaller mixed sample. Read `summaries.articles.groups.replay150` for the mean of per-page F1. The timing protocol in `summaries.replay` pools four-token counts before scoring. Its F1 gives more weight to longer pages.

Check both revisions and print the changed rows. The overlap check compares all 150 article rows across the large run, the smaller replay and the Go run, including each status and output digest.

```sh
d=benchmarks/reader_examples
first=ad9ed82826e4566538c796409a5062c025761828159ec3830a1538fed3d161f0
python3 -IBS "$d/paired.py" --build "$first" --file "$d/layouts.json"
python3 -IBS "$d/changes.py" "$d/panels.json" "$d/layouts.json" --articles --pages
python3 -IBS "$d/changes.py" "$d/layouts.json" "$d/credits.json" --articles --pages
python3 -IBS "$d/changes.py" "$d/layouts.json" "$d/credits.json" --pages
python3 -IBS "$d/focus_timing.py" --layouts
python3 -IBS "$d/focus_timing.py" --credits
python3 -IBS "$d/test_cards.py"
```

To collect new samples, [prepare the licensed data and run the six protocols](../wcxb/boundaries/#run-the-readers-again). Use the release for `BEFORE` and the new executable for `AFTER`. For other CLI tasks, use the [comparison environment](../competition/#reproduce-a-run) and run `python3 -IB benchmarks/iterations/links.py "$AFTER"` for the link batch.

The separate three-reader timing requires the original binaries. Set `LISTING` to the first build and use the latest build as `AFTER`. All three identify themselves as 0.70.0. The driver checks each SHA-256 before and after the run.

```sh
taskset -c "$CPU" "$py" -B benchmarks/reader_examples/focus_timing.py --credits \
  --wcxb "$WCXB" --readers "$BEFORE" "$LISTING" "$AFTER" \
  --measure "$out/credit_timing.json"
```
