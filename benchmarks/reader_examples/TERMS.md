# What does 22 cm measure?

On the [handlebar bag page](../local_pages/editorial/m-satchel.html), the previous focused reader kept “22 cm between seams” and dropped “Width.” A reader could mistake that number for the bag's height.

The [revised reader](https://github.com/mstuart/blood-spider/commit/266bba978b6e22ff472afd73381bad5f800bfaa9) keeps a short, unlinked term when the reader selected text in the adjacent definition. It checks the surrounding list and skips navigation and controls. Other definitions still need their own evidence.

```sh
./spider markdown benchmarks/local_pages/editorial/m-satchel.html --focus
```

Look for **Width** before **22 cm between seams**. If you need to import a measurement, [check the exact label in the HTML](../../docs/agents.md#check-a-measurement-against-its-label). The reader still skips the color options in a form.

## What did the change cost in accuracy?

The bag page went from 0.9392 to 0.9508 word F1 and from 0.8343 to 0.9153 four-token F1. That tied Trafilatura on this page. We used the failure to develop the change. Keep the [original results on twelve synthetic pages](../local_pages/editorial/) separate from this rerun.

Only eleven outputs changed across the three mixed groups compared with the [previous reader](CARDS.md). Each cell shows the previous build first and the revised build second. Sites have equal weight. Wins and losses count individual pages.

| Group | Word F1 | Four-token F1 | Word wins / losses | Four-token wins / losses |
| --- | ---: | ---: | ---: | ---: |
| 253 WCXB development pages | 0.798382 / 0.798378 | 0.751726 / 0.751697 | 1 / 1 | 0 / 2 |
| 102 WCXB transfer pages | 0.845983 / 0.846008 | 0.802617 / 0.802746 | 1 / 0 | 1 / 0 |
| 5,593 WebMainBench pages | 0.846635 / 0.846639 | 0.823620 / 0.823632 | 6 / 2 | 6 / 2 |

- Both measures slipped on the 253-page group. One page gained four extra words. Another gained ten matching words but lost seven matching four-token sequences.
- The transfer page gained two matching words and eight matching sequences.
- WebMainBench gained 20 matching words, 32 extra words and 37 matching sequences. One page contributed 27 of the extra words.

## How does Spider compare with Trafilatura?

Every group below contains **previously scored pages**. We used the 330 development articles, 253 mixed pages and WebMainBench during development. The other groups are regression checks. We used Murrough Foley's [WCXB](../wcxb/) under CC BY 4.0 and OpenDataLab's [WebMainBench](../regions/) under Apache 2.0.

Each pair gives the revised build first and Trafilatura 2.4.0 second. Each article gets one vote. Each mixed site gets one vote after averaging its pages. The means include empty and failed answers. Neither reader had an error. Neither timed out on WebMainBench. We reran both readers on WCXB and used [archived Trafilatura answers](../regions/READERS69.md#what-changed-on-mixed-pages) on WebMainBench.

| Sample | Word F1 | Four-token F1 | Empty | Word wins / losses / ties |
| --- | ---: | ---: | ---: | ---: |
| 775 articles | 0.95610 / 0.94757 | 0.94473 / 0.93404 | 5 / 0 | 355 / 283 / 137 |
| Same articles with retry | 0.95867 / 0.94757 | 0.94727 / 0.93404 | 3 / 0 | 356 / 281 / 138 |
| 150 of those articles | 0.95528 / 0.96810 | 0.94655 / 0.95752 | 1 / 0 | 66 / 55 / 29 |
| 253 mixed pages | 0.79838 / 0.78328 | 0.75170 / 0.72800 | 1 / 0 | 121 / 129 / 3 |
| 102 mixed pages | 0.84601 / 0.81332 | 0.80275 / 0.77637 | 0 / 0 | 46 / 56 / 0 |
| 5,593 WebMainBench pages | 0.84664 / 0.81803 | 0.82363 / 0.79073 | 0 / 1 | 2,858 / 2,511 / 224 |

**Trafilatura led on the 150 replay articles** and won more individual WCXB mixed pages on word F1. Spider had higher averages on the 775 articles and all three mixed groups. Its article counts, statuses and output digests matched the [prior run](CARDS.md#where-did-each-reader-win) in both modes. The retry recovered two empty development articles.

We resampled whole sites 10,000 times. These 95% intervals for Spider minus Trafilatura include zero for both WCXB mixed groups. A different set of sites could reverse the order.

| Sample | Word F1 difference | Four-token F1 difference |
| --- | ---: | ---: |
| 775 articles with retry | +0.00405 to +0.01812 | +0.00578 to +0.02074 |
| 253 mixed pages | −0.00909 to +0.04021 | −0.00194 to +0.04999 |
| 102 mixed pages | −0.00324 to +0.07354 | −0.01018 to +0.06735 |

## How fast were the readers?

We timed warm workers on one Linux x86-64 CPU per comparison. We rotated worker order for six rounds on 775 WCXB articles and both mixed groups. The separate 150-article replay and 128-page WebMainBench sample each used four rounds. Both readers ran live on the timing sample. Rates exclude downloads, rendering, setup and scoring. Memory is median retained proportional set size after each pass. The replay kept three Spider workers and one Trafilatura worker open. PSS divides shared pages between processes. Peak use can be higher.

| Sample | Spider pages/s | Trafilatura pages/s | Spider MiB | Trafilatura MiB |
| --- | ---: | ---: | ---: | ---: |
| 775 articles | 465.1 | 28.0 | 14.5 | 51.8 |
| Same articles with retry | 538.9 | 28.0 | 15.3 | 51.8 |
| 150 replay articles | 444.2 | 30.1 | 5.6 | 38.5 |
| 253 mixed pages | 245.6 | 9.7 | 30.8 | 82.0 |
| 102 mixed pages | 422.3 | 18.5 | 9.9 | 36.2 |
| 128 WebMainBench pages | 593.5 | 15.8 | 8.4 | 37.8 |

In a separate four-pair run on 150 replay articles, Spider finished ahead in every pair. It processed 608.2 pages/s and retained 9.1 MiB. Go processed 53.0 pages/s and retained 12.7 MiB. Go Readability 2.1.3 returned all 150 articles and scored 0.95436 and 0.94654. Spider returned 149. Its small lead in mean F1 [could reflect the choice of sites](../wcxb/boundaries/#did-the-reader-choice-matter).

### How much did the extra check cost?

On the 253 and 102 pages, the revised build trailed the 0.70 release in the six-round comparison. The release processed 262.8 and 579.7 pages/s and retained 30.4 and 9.4 MiB. Other work ran on this host, so compare readers within each run.

We [repeated the comparison](term_timing.json) with only the release, the previous reader and the revised reader. Each of six worker orders ran twice after warmup. Every round used the same files for all three readers and checked every answer and status.

| Sample | Release pages/s | Previous pages/s | Revised pages/s | Revised faster than previous |
| --- | ---: | ---: | ---: | ---: |
| 253 pages | 203.9 | 242.2 | 215.8 | 7 of 12 |
| 102 pages | 394.3 | 438.8 | 415.4 | 5 of 12 |

The revised reader won six of twelve paired rounds against the release on each group. Against the previous reader, it had lower median throughput on both groups. The individual time ratios tell a more mixed story. At the median of the paired ratios it used 5.5% less time on the larger group and 13.5% more on the smaller group. It retained 27.6 vs. 33.4 MiB on the larger group and 10.1 MiB for both on the smaller one. These runs don't show a consistent speed advantage over earlier Spider builds.

## Verify or rerun

The release and experimental executables both report `spider 0.70.0`. Use the commit above and the executable digest in [the compact report](terms.json) to identify this build.

From the repository root, run the following with Python 3.12. These checks work offline without the original HTML. The second command prints changed page IDs and the differences in matched words, extra words, matched sequences and F1.

```sh
d=benchmarks/reader_examples
python3 -IBS "$d/paired.py" --build 4586be31bd203156c3b94c910e2d299634da6ac94446cc02fc89ac81555c9abf \
  --file "$d/terms.json"
python3 -IBS "$d/changes.py" "$d/labels.json" "$d/terms.json" --pages
python3 -IBS "$d/test_focus_timing.py"
python3 -IBS "$d/focus_timing.py" --terms
```

For a fresh run use the [six reader commands and licensed inputs](../wcxb/boundaries/#run-the-readers-again). Set `BEFORE` to the release and `AFTER` to this build. Set `LABELS` to the [previous reader](https://github.com/mstuart/blood-spider/commit/9528c72ff29a6c132fc3e4878d29e6cca14ca6f6) to repeat the three-build comparison.

```sh
taskset -c "$CPU" "$py" -B benchmarks/reader_examples/focus_timing.py --terms \
  --wcxb "$WCXB" --readers "$BEFORE" "$LABELS" "$AFTER" \
  --measure "$out/term_timing.json"
```
