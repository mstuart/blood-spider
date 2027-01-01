# When does a link belong in the answer?

A library announcement says replacement cards are free. A preview below it advertises color printing for 20 cents a page. Including that preview could put a price on the wrong service. On the library's directory, dropping the same information would leave the reader without an answer.

Try the [two library examples](../../examples/README.md#find-the-right-library-fee). Use `article` for the announcement. Use `markdown --focus` to read the directory, then [check the service and price together](../../docs/agents.md#keep-a-price-with-its-service).

## What changed?

We compared the [previous reader](GUIDES.md) with a [first build](https://github.com/mstuart/blood-spider/commit/364f318942b0f3819bcb9ff9a8f8821052f31dfd) and a [second build](https://github.com/mstuart/blood-spider/commit/9528c72ff29a6c132fc3e4878d29e6cca14ca6f6). Both experimental builds report `spider 0.70.0`. Identify each by its commit and executable hash.

- **Articles.** The first build removed linked thumbnail previews on two of 330 development articles. It dropped 462 extra words without losing a matched word or four-token sequence. Word F1 rose from 0.949 to 0.985 on one page and from 0.798 to 0.896 on the other. [Review the counts](../figures/results-grids.json).
- **Directories.** A heading and its description can share one large link. The first build restored three groups of service descriptions on 253 development pages. It gained 326 matching words and 72 extra words. Both scores rose on all three pages. The other 250 pages kept their previous answers.
- **A cost on WebMainBench.** One of 5,593 answers changed. It gained 100 matching words, 114 extra words and only one matching four-token sequence. Site word F1 edged up from 0.846633 to 0.846635. Four-token F1 fell from 0.823630 to 0.823620.
- **Markdown.** The second build put each linked heading and description on its own line. It removed the generated heading prefix from inside the link label while preserving literal hashes. It changed three outputs on the 253 pages, one on the 102 pages and three on WebMainBench. The counts and statuses stayed the same.

## Where did each reader win?

We used [WCXB](../wcxb/) from Murrough Foley under CC BY 4.0 and [WebMainBench](../webmain/) from OpenDataLab under Apache 2.0. **We had scored every page before.** We used the 330 development articles, 253 mixed pages and WebMainBench during development. The other groups are regression checks. The [twelve new synthetic pages](../local_pages/editorial/) have separate first results. None of these measures establishes performance on unfamiliar sites.

Each pair shows the second build first and Trafilatura 2.4.0 second. Each article gets one vote. For mixed pages we average within each site, then give each site one vote. Wins, losses and ties count individual pages. All results include empty answers and errors. Both readers had zero errors and no WebMainBench timeouts.

| Sample | Word F1 | Four-token F1 | Empty | Word wins / losses / ties |
| --- | ---: | ---: | ---: | ---: |
| 775 articles | 0.95610 / 0.94757 | 0.94473 / 0.93404 | 5 / 0 | 355 / 283 / 137 |
| Same articles with retry | 0.95867 / 0.94757 | 0.94727 / 0.93404 | 3 / 0 | 356 / 281 / 138 |
| 330 development articles with retry | 0.95858 / 0.94126 | 0.94868 / 0.92906 | 2 / 0 | 146 / 130 / 54 |
| 295 comparison articles | 0.96049 / 0.94419 | 0.94604 / 0.92766 | 0 / 0 | 144 / 96 / 55 |
| 150 replay articles | 0.95528 / 0.96810 | 0.94655 / 0.95752 | 1 / 0 | 66 / 55 / 29 |
| 253 mixed pages | 0.79838 / 0.78328 | 0.75173 / 0.72800 | 1 / 0 | 121 / 129 / 3 |
| 102 mixed pages | 0.84598 / 0.81332 | 0.80262 / 0.77637 | 0 / 0 | 46 / 56 / 0 |
| 5,593 WebMainBench pages | 0.84663 / 0.81803 | 0.82362 / 0.79073 | 0 / 1 | 2,858 / 2,511 / 224 |

**Trafilatura led on the 150 replay articles.** It returned text for every WCXB page. Spider gained two answers from `--resolve-streams`, both on development pages. The flag changed neither comparison nor replay scores.

Spider led on the mixed averages, but Trafilatura won more individual WCXB mixed pages on word F1. On four-token F1, Spider won 127 and lost 123 on the 253-page group, with three ties. It won 46 and lost 56 on the 102-page group.

These 95% intervals show Spider minus Trafilatura over 10,000 resamples of whole sites. Both intervals include zero on each WCXB mixed group. A different sample of sites could reverse the ranking.

| Sample | Word F1 difference | Four-token F1 difference |
| --- | ---: | ---: |
| 775 articles | +0.00043 to +0.01610 | +0.00232 to +0.01873 |
| Same articles with retry | +0.00405 to +0.01812 | +0.00578 to +0.02074 |
| 150 replay articles | −0.03663 to +0.00502 | −0.03508 to +0.00745 |
| 253 mixed pages | −0.00909 to +0.04020 | −0.00193 to +0.05000 |
| 102 mixed pages | −0.00325 to +0.07351 | −0.01041 to +0.06722 |

## What did extraction cost?

We rotated warm workers over six timed rounds on WCXB and four on the 128-page WebMainBench sample. Each comparison ran on one Linux x86-64 CPU. Rates exclude setup, downloads, rendering and scoring. Memory is median retained proportional set size (PSS) after a pass. Peak memory can be higher. Other builds and checks ran on this host. Compare readers within the same run.

| Sample | Spider pages/s | Trafilatura pages/s | Spider MiB | Trafilatura MiB |
| --- | ---: | ---: | ---: | ---: |
| 775 articles | 332.8 | 21.6 | 14.9 | 52.8 |
| Same articles with retry | 405.9 | 21.6 | 15.0 | 52.8 |
| 150 replay articles | 621.0 | 31.9 | 5.5 | 40.5 |
| 253 mixed pages | 200.9 | 8.7 | 30.4 | 80.9 |
| 102 mixed pages | 573.6 | 21.4 | 8.5 | 37.3 |
| 128 WebMainBench pages | 578.2 | 23.7 | 7.9 | 37.3 |

The [first build](grids.json) processed 302.3 articles/s by default and 342.1 with retry against 17.7 for Trafilatura. It retained 14.8 and 14.9 MiB against 50.5 MiB. On the second build, retry finished first in three of six rounds. Both modes finished ahead of Trafilatura in every round. Choose retry for recovery.

### Did the reader slow down?

In the six-round run the second build trailed Spider 0.70 on both WCXB mixed groups. The release processed 233.5 and 590.0 pages/s. It retained 30.3 and 9.2 MiB. The first build finished ahead of 0.70 on 253 pages (363.7 vs. 354.0 pages/s) and behind on 102 (588.8 vs. 590.0).

We also [rotated the three experimental builds](card_timing.json) without a Python reader between runs. Each worker order ran twice after a warmup. We changed the page order each round and checked the status and digest of every answer.

| Pages | Previous pages/s | First build pages/s | Second build pages/s | Second faster than previous |
| --- | ---: | ---: | ---: | ---: |
| 253 | 225.3 | 236.6 | 257.3 | 11 of 12 |
| 102 | 401.9 | 419.7 | 415.3 | 4 of 12 |

Compared with the previous build, the second build retained more memory on 253 pages (30.1 vs. 27.8 MiB) and less on 102 (7.1 vs. 9.6 MiB). On 102 pages the second build had higher median throughput but took 5.2% longer at the median of the paired time ratios. The ranking depends on the sample and how you summarize it.

### How did Go Readability compare?

On the same 150 replay articles, Go Readability 2.1.3 scored 0.95436 word F1 and 0.94654 four-token F1. It returned all 150 articles. Spider scored 0.95528 and 0.94655 and returned 149. The [paired word interval](../wcxb/boundaries/#did-the-reader-choice-matter) includes zero. In a separate run Spider finished first in four of four timed pairs. It processed 648.5 pages/s and retained 9.1 MiB. Go processed 64.7 pages/s and retained 12.8 MiB.

## What about selectors, links and tables?

The [five-task run](competition-labels.json) used the [original local fixtures](../competition/). The table reports medians in milliseconds. All readers matched every requested item unless a count appears below. Spider starts a process for each command or batch. Python libraries run inside the measuring process.

| Task | Spider | Other library |
| --- | ---: | --- |
| Return 1,000 titles as JSON strings | 4.08 | Scrapling 0.5.4 took 5.85 and lxml 6.2.1 took 6.28 |
| Import seven sitemap cases | 2.91 | Scrapy 2.20.0 took 8.93 |
| Read 16 metadata fields | 3.07 in a batch, 13.89 separately | Trafilatura 2.4.0 took 2.09 and matched 14 fields |
| Render 12 table cases | 4.50 in a batch, 39.02 separately | markdownify 1.2.4 took 6.06 and passed eight |

The link task had unequal work. Scrapy read four destinations in memory in 0.39 ms. Spider took 5.90 ms to check robots rules, load the index and fetch all four pages on a loopback server. Both got the four destinations right.

We [ran a second link check](links-labels.json) on the **same 100 saved pages** without fetching anything. Both returned all 100 ordered lists. Spider's `batch links` took 3.81 ms including startup and JSON decoding. Scrapy's `LinkExtractor` took 17.64 ms. The [driver](../iterations/links.py) ran seven samples per reader in fixed groups, so changes in load could favor one reader.

## Verify the results

From the repository root with Python 3.12, run these checks without network access or HTML. They restore shared rows from earlier runs and check each report against its digest. The compact [second record](labels.json) stores changed answers as counts and hashes.

```sh
d=benchmarks/reader_examples
python3 -IBS "$d/paired.py" --build 2dd433ae5712a054fbe9f282421ee15b11e5b83d76ead9a0f3561aa1b2f77406 \
  --file "$d/grids.json"
python3 -IBS "$d/paired.py" --build 1b7eea66da794ee1acdc0547d29ccb5e9b50076337c9010d5656d5eedec47e9a \
  --file "$d/labels.json"
python3 -IBS "$d/changes.py" "$d/guides.json" "$d/grids.json" --pages
python3 -IBS "$d/changes.py" "$d/grids.json" "$d/labels.json"
python3 -IBS "$d/test_focus_timing.py"
python3 -IBS "$d/focus_timing.py" --cards
python3 -IBS "$d/test_cards.py"
```

To repeat the measurements, follow the [six reader commands and licensed inputs](../wcxb/boundaries/#run-the-readers-again). Set `AFTER` to the executable you want to measure. We reran both readers on WCXB. For all 5,593 WebMainBench pages we reran Spider against [archived Trafilatura answers](../regions/READERS69.md#what-changed-on-mixed-pages). Only the 128-page timing launched both workers for WebMainBench.

To repeat the three-build comparison, use the [pinned executables](focus_timing.py) in order. Set `GUIDES` to the [earlier reader](https://github.com/mstuart/blood-spider/commit/43e3ac21333e072e8ab606a307c67b353cd4a98e), `GRIDS` to the first build and `LABELS` to the second. Keep the CPU, Python environment, data and output directory from the six reader commands.

```sh
taskset -c "$CPU" "$py" -B benchmarks/reader_examples/focus_timing.py --cards \
  --wcxb "$WCXB" --readers "$GUIDES" "$GRIDS" "$LABELS" \
  --measure "$out/card_timing.json"
```

For the smaller tasks, [install the comparison dependencies](../competition/#reproduce-a-run) in a separate virtual environment. Use its Python interpreter for both commands. The first command needs a loopback socket.

```sh
.venv/bin/python -IB benchmarks/competition/run.py --spider ./spider --require-complete
.venv/bin/python -IB benchmarks/iterations/links.py ./spider
```
