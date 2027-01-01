# Should you retry an empty guide?

Use `article` first. Try `--resolve-streams` when the body is empty and the file already contains the story. Check the recovered headline against the saved page before you use the answer. A second read cannot fetch missing text.

```sh
python3 examples/verify_story.py examples/articles/saved-guide.html
```

In the [shoreline example](../../examples/articles/saved-guide.html), the first read finds the name of the publication. The retry returns four paragraphs, including a reminder to check the tide. A hidden editorial note stays out. [See what the reader checks](../../docs/articles.md#recover-a-story-split-across-saved-html).

## What did the changes fix?

We compared the [previous reader](README.md), the [first pass](https://github.com/mstuart/blood-spider/commit/5d2c551729c6da5416873909a75751a89e86169c) and the [revised guide reader](https://github.com/mstuart/blood-spider/commit/43e3ac21333e072e8ab606a307c67b353cd4a98e). All three report version 0.70.0. Use the commit or executable digest to identify the build.

- **Menus pasted into an article.** On one development page, removing a repeated menu raised word F1 from 0.764 to 0.992. The reader dropped 1,944 extra words and lost 15 matched words. A change in the last copy or a lack of separate prose keeps the text. [Check all 480 outputs](../figures/).
- **A guide saved without its scripts.** The first pass recovered the example above but still missed a long guide on the development set. Its tables and callouts outweighed the paragraphs. The revision lets long unlinked callouts count as supporting text. It still requires four substantial paragraphs, matching page structure and an independently declared headline. The guide went from empty to 0.988 word F1. The default answer stayed empty.
- **Image URLs in a specification list.** The focus reader now omits consecutive plain image fields in a concealed list when prose precedes it. Linked resources, captions and other specifications stay eligible. Compared with the previous reader, this improved one of 253 pages and left the other 252 unchanged. All 102 transfer pages stayed the same.

## Where did each reader win?

**These are previously scored pages.** We used development pages to design the changes. The other groups serve as regression checks, including the 102-page transfer group. None is an independent test of performance on new sites.

Each pair shows Spider first and Trafilatura 2.4.0 second. We gave each article one vote. For mixed pages we averaged scores within each site and gave each site one vote. Wins and losses count pages. All means include empty results and errors. Spider and Trafilatura had zero errors on these samples and no WebMainBench timeouts.

| Sample | Word F1 | Four-token F1 | Empty | Word wins / losses / ties |
| --- | ---: | ---: | ---: | ---: |
| WCXB · 775 articles | 0.95593 / 0.94757 | 0.94455 / 0.93404 | 5 / 0 | 354 / 284 / 137 |
| Same 775 articles with retry | 0.95850 / 0.94757 | 0.94709 / 0.93404 | 3 / 0 | 355 / 282 / 138 |
| 330 development articles with retry | 0.95817 / 0.94126 | 0.94828 / 0.92906 | 2 / 0 | 145 / 131 / 54 |
| 295 comparison articles | 0.96049 / 0.94419 | 0.94604 / 0.92766 | 0 / 0 | 144 / 96 / 55 |
| 150 replay articles | 0.95528 / 0.96810 | 0.94655 / 0.95752 | 1 / 0 | 66 / 55 / 29 |
| WCXB · 253 mixed pages | 0.79649 / 0.78328 | 0.74957 / 0.72800 | 1 / 0 | 120 / 130 / 3 |
| WCXB · 102 mixed pages | 0.84598 / 0.81332 | 0.80262 / 0.77637 | 0 / 0 | 46 / 56 / 0 |
| WebMainBench · 5,593 mixed pages | 0.84663 / 0.81803 | 0.82363 / 0.79073 | 0 / 1 | 2,858 / 2,511 / 224 |

The first pass with retry scored 0.95722 and 0.94584 on 775 articles. It recovered one of five empty results. The revision recovered two. All of the gains from retry came from development pages. The 295 and 150 rows show the same scores with either setting.

**Trafilatura led on the 150-article group.** It found text on every WCXB page. Spider led on average on both WCXB mixed groups, but Trafilatura won more individual pages. Larger gains on the pages Spider won explain that difference.

We resampled whole sites 10,000 times. The table shows the 95% intervals for Spider minus Trafilatura. The intervals for both WCXB mixed samples include zero for both measures. A different set of sites could reverse the ranking.

| Sample | Word F1 difference | Four-token F1 difference |
| --- | ---: | ---: |
| 775 articles | +0.00033 to +0.01587 | +0.00217 to +0.01847 |
| 775 articles with retry | +0.00395 to +0.01787 | +0.00566 to +0.02050 |
| 295 comparison articles | +0.00714 to +0.02663 | +0.00799 to +0.03013 |
| 150 replay articles | −0.03663 to +0.00502 | −0.03508 to +0.00745 |
| 253 mixed pages | −0.01127 to +0.03873 | −0.00389 to +0.04814 |
| 102 mixed pages | −0.00325 to +0.07351 | −0.01041 to +0.06722 |

## What did extraction cost?

Each comparison ran on one Linux x86-64 CPU. We rotated warm workers over six timed rounds on WCXB and four on the 128-page WebMainBench sample. Rates exclude setup, network requests, browser rendering and scoring. Memory is median retained proportional set size (PSS) after a pass. It does not measure peak memory. The host also ran builds and checks on other cores. Compare workers in the same run. Absolute rates varied across runs.

| Sample | Spider pages/s | Trafilatura pages/s | Spider MiB | Trafilatura MiB |
| --- | ---: | ---: | ---: | ---: |
| 775 articles | 269.7 | 20.6 | 14.8 | 48.2 |
| Same articles with retry | 348.6 | 20.6 | 14.9 | 48.2 |
| 150 replay articles | 644.5 | 36.7 | 5.3 | 36.4 |
| 253 mixed pages | 286.1 | 9.6 | 29.8 | 84.3 |
| 102 mixed pages | 635.0 | 23.9 | 9.3 | 36.7 |
| 128 WebMainBench pages | 860.4 | 28.8 | 10.2 | 41.0 |

Spider finished ahead of Trafilatura on every timed article pass. The retry finished faster than the default reader in four of six rounds here and only two of six on the first pass. The first build processed 499.4 pages/s by default and 479.2 with retry, against 21.5 for Trafilatura. Treat the change in order as timing variation. Use the flag for recovery.

### Did the mixed reader slow down?

In the six-round comparison above, the revised reader processed fewer pages per second than the 0.70 baseline on both samples (286.1 vs. 294.2 and 635.0 vs. 647.5). It used less retained memory (29.8 vs. 31.8 MiB and 9.3 vs. 10.8 MiB). The first build also trailed the baseline on 253 pages (243.9 vs. 272.7). On 102 pages it had a higher median rate (351.6 vs. 332.3) but finished first in only two of six paired rounds.

We [repeated the timing](focus_timing.json) with three Spider builds. We ran every worker order twice after warmup, checked each answer and status against its reference and changed the page order each round.

| Pages | 0.70 pages/s | Previous reader pages/s | Revised reader pages/s | Revised faster than 0.70 |
| --- | ---: | ---: | ---: | ---: |
| 253 | 357.1 | 357.5 | 362.6 | 9 of 12 |
| 102 | 623.7 | 615.8 | 619.3 | 6 of 12 |

The slowdown on 253 pages did not repeat. On 102 pages the median paired time differed by less than 0.1% from 0.70. Neither comparison establishes a consistent speed gain.

### How did Go Readability compare?

On the 150 replay articles, Go Readability 2.1.3 scored 0.95436 word F1 and 0.94654 four-token F1. Spider scored 0.95528 and 0.94655. Go returned all 150 articles. Spider returned 149. The [paired word interval](../wcxb/boundaries/#did-the-reader-choice-matter) includes zero. In the separate four-pair timing, Spider processed 675.8 pages/s and retained 8.2 MiB. Go processed 77.8 pages/s and retained 12.7 MiB. Spider finished first in all four pairs.

## Verify the comparison

Run these checks with Python 3.12 from the repository root. They need no HTML or network. Each compact record contains the new measurements, changed answers as counts and hashes, and a digest of each complete report. The verifier restores shared rows, checks the reports and prints the mixed-page intervals.

```sh
d=benchmarks/reader_examples
python3 -IBS "$d/test_paired.py"
python3 -IBS "$d/paired.py" --build c3de04a8425685e91878aac9237a6da8544e1e731e9b4b01d21e7c38237d9708 \
  --file "$d/menus.json"
python3 -IBS "$d/paired.py" --build 74883b3cbb6ffc43cbd1b13925b26492ec1aa0935cbdd8911396cfb19e304edd \
  --file "$d/guides.json"
python3 -IBS "$d/test_focus_timing.py"
python3 -IBS "$d/focus_timing.py"
```

To repeat the measurements, use the [six reader commands and licensed inputs](../wcxb/boundaries/#run-the-readers-again). Set `AFTER` to the build you want to measure. WCXB runs both readers on the same saved files. The full WebMainBench comparison reruns Spider against [archived Trafilatura answers](../regions/READERS69.md#what-changed-on-mixed-pages). Only the 128-page timing run launches both workers for WebMainBench.

The compact format expects the same protocol and unchanged 150-page replay rows. Keep the full reports when a reader changes those rows.

To repeat the three-build timing, use the exact executables identified by [the timing script](focus_timing.py). Set `PREVIOUS` to the earlier reader from [787b9e3](https://github.com/mstuart/blood-spider/commit/787b9e3ae37e333a69527fafdce22411045e5268). Run from the repository root with the same WCXB checkout and offline Python environment.

```sh
taskset -c "$CPU" "$py" -B benchmarks/reader_examples/focus_timing.py \
  --wcxb "$WCXB" --readers "$BEFORE" "$PREVIOUS" "$AFTER" \
  --measure "$out/focus-timing.json"
```
