# Which links belong in the answer?

A list of services can be the reason you opened a page. A list of related stories can distract from it. The [unreleased reader](https://github.com/mstuart/blood-spider/commit/31df4bb2c0f37d127cf392c4d7409a9f5650689a) checks the text and structure around the links before adding them to focused Markdown. The article reader also distinguishes a final booking panel from ticket rules inside a story.

## Try a saved page

From the repository root, [build the CLI](../../README.md#build-and-run) and run these commands. Both work offline.

```sh
f=benchmarks/local_pages/field_notes
./spider markdown "$f/indexer.html" --focus
./spider extract "$f/indexer.html" --css 'main dl > dt, main dl > dd' --values
```

Look for all three exit codes in the Markdown. The HTML query returns the codes and descriptions in document order. For this manual, `1` means **at least one note was skipped**. The earlier reader stopped after `0`. For controls like a purchase button, [read the label directly](../../docs/agents.md#find-a-button-missing-from-markdown).

## What changed?

We froze [twelve new examples](../local_pages/field_notes/) before either reader saw them. Two agents wrote the fictional HTML and references without seeing the code or previous results. Spider had the higher six-article average. Trafilatura had the higher six-page mixed average. After we reviewed the misses, Spider recovered linked service names and exit codes and dropped a shipping promotion. It tied Trafilatura on all six mixed pages. Both missed a button. These are small synthetic examples. Keep [the first scores](../local_pages/field_notes/first.json) separate from the development rerun.

We then measured each change on the larger datasets.

- The [directory reader](directory.json) recovered **603 matching words and 600 matching four-token sequences** with no extra words on one development directory. All other scores and output digests matched the [previous reader](TERMS.md) on the three mixed groups and both article modes.
- The [endnote reader](supplements.json) protects related links marked by an accessible name or heading. It also handles an empty entry in a linked endnote list. Every item still needs a note identifier and a return anchor. A visible return label keeps the list eligible for extraction.

  On one [development article](../figures/), the endnote change removed 2,055 extra words but lost 40 matching words. It dropped 2,095 extra sequences without losing a four-token match. The same build treated a CSS class containing `promo` as a reason to skip the entire directory. The earlier gain disappeared.
- The [revised reader](panels.json) keeps a directory when individual cards share a promotional style. It still drops explicitly labeled recommendations. [Regression tests](../../src/focus_document_tests.blood) cover both cases.

Compared with the [definition list reader](TERMS.md), two of 6,723 inputs changed. Both article modes trimmed the same endnote list. Focused Markdown recovered the directory. All 295 comparison articles, 150 replay articles, 102 transfer pages and 5,593 WebMainBench answers stayed the same.

## How accurate were the readers?

These are **previously scored pages**. We used the 330 development articles, 253 mixed pages and WebMainBench during development. The other samples check regressions. The 775 articles come from 754 sites and include the 330, 295 and 150 groups. We have no fresh independent web evaluation for this build. We used Murrough Foley’s [WCXB](../wcxb/) under CC BY 4.0 and OpenDataLab’s [WebMainBench](../regions/) under Apache 2.0.

Each pair shows Spider first and Trafilatura 2.4.0 second. Each article has equal weight. Each mixed site has equal weight after averaging its pages. Wins, losses and ties count individual pages. Empty and failed answers score zero. Both readers had zero errors. Neither timed out on WebMainBench. We ran both readers on WCXB. For WebMainBench we reran Spider and compared its answers with the [archived Trafilatura output](../regions/READERS69.md#what-changed-on-mixed-pages).

| Sample | Word F1 | Four-token F1 | Empty | Word wins / losses / ties | Four-token wins / losses / ties |
| --- | ---: | ---: | ---: | ---: | ---: |
| 775 articles | 0.95630 / 0.94757 | 0.94492 / 0.93404 | 5 / 0 | 355 / 283 / 137 | 353 / 287 / 135 |
| Same 775 with retry | 0.95886 / 0.94757 | 0.94746 / 0.93404 | 3 / 0 | 356 / 281 / 138 | 354 / 285 / 136 |
| 330 development articles | 0.95301 / 0.94126 | 0.94318 / 0.92906 | 4 / 0 | 145 / 132 / 53 | 143 / 133 / 54 |
| 295 comparison articles | 0.96049 / 0.94419 | 0.94604 / 0.92766 | 0 / 0 | 144 / 96 / 55 | 147 / 95 / 53 |
| 150 replay articles | 0.95528 / 0.96810 | 0.94655 / 0.95752 | 1 / 0 | 66 / 55 / 29 | 63 / 59 / 28 |
| 253 mixed development pages | 0.79972 / 0.78328 | 0.75306 / 0.72800 | 1 / 0 | 122 / 128 / 3 | 128 / 122 / 3 |
| 102 mixed transfer pages | 0.84601 / 0.81332 | 0.80275 / 0.77637 | 0 / 0 | 46 / 56 / 0 | 46 / 56 / 0 |
| 5,593 WebMainBench pages | 0.84664 / 0.81803 | 0.82363 / 0.79073 | 0 / 1 | 2,858 / 2,511 / 224 | 2,808 / 2,551 / 234 |

**Trafilatura led on the 150 replay articles** and won more individual WCXB mixed pages on word F1. Spider had the higher averages across all 775 articles and each mixed group. The [optional retry](../../docs/articles.md) recovered two empty development articles. It left the 150-page result unchanged.

We resampled whole sites 10,000 times, keeping page weights for articles and site weights for mixed pages. The paired 95% intervals show the F1 difference between Spider and Trafilatura. Both WCXB mixed intervals include zero on each measure. New sites could reverse the order.

| Sample | Word F1 difference | Four-token F1 difference |
| --- | ---: | ---: |
| 775 articles | +0.00065 to +0.01629 | +0.00249 to +0.01890 |
| Same 775 with retry | +0.00431 to +0.01825 | +0.00597 to +0.02091 |
| 330 development articles | -0.00137 to +0.02462 | +0.00082 to +0.02736 |
| 295 comparison articles | +0.00714 to +0.02663 | +0.00799 to +0.03013 |
| 150 replay articles | -0.03663 to +0.00502 | -0.03508 to +0.00745 |
| 253 mixed development pages | -0.00784 to +0.04138 | -0.00061 to +0.05131 |
| 102 mixed transfer pages | -0.00324 to +0.07354 | -0.01018 to +0.06735 |

## How fast were the readers?

We timed warm workers on Linux x86-64 with one logical CPU per comparison. We rotated worker order across six rounds for 775 articles and both mixed groups. The separate 150-article replay and 128-page WebMainBench sample each used four rounds. Both readers ran live in every timing comparison. Other jobs shared the host, so compare workers within a run.

Rates exclude downloads, browser rendering, startup and scoring. Memory is the median proportional set size (PSS) per worker after a pass. PSS divides shared pages among processes. Peak memory can be higher.

| Sample | Spider pages/s | Trafilatura pages/s | Spider MiB | Trafilatura MiB |
| --- | ---: | ---: | ---: | ---: |
| 775 articles | 614.9 | 35.2 | 14.8 | 52.7 |
| Same 775 with retry | 688.4 | 35.2 | 15.1 | 52.7 |
| 150 replay articles | 786.6 | 48.8 | 5.8 | 39.5 |
| 253 mixed pages | 157.0 | 7.3 | 28.4 | 83.8 |
| 102 mixed pages | 490.2 | 19.7 | 10.5 | 36.9 |
| 128 WebMainBench pages | 758.6 | 18.8 | 10.0 | 38.3 |

Both Spider modes finished ahead of Trafilatura in all six article rounds. Retry also finished ahead of the default in four rounds. Use retry to recover empty answers. Its speed depends on the workload and host load.

The 150-page run kept three Spider workers and one Trafilatura worker open. Measuring each worker alone gave **10.0 MiB for Spider and 38.8 MiB for Trafilatura**.

In four separate warm pairs on the same 150 articles, Spider finished ahead of Go Readability 2.1.3 in all four. Spider processed 886.5 pages/s and retained 9.7 MiB. Go processed 97.9 pages/s and retained 12.9 MiB. Go returned all 150 articles without errors and scored 0.95436 word F1 and 0.94654 four-token F1. Spider returned 149. The [per-page comparison](../wcxb/boundaries/#did-the-reader-choice-matter) leaves the accuracy order uncertain. Go retained less memory in an [earlier 388-page prose comparison](../regions/READERS70.md#where-did-go-readability-lead).

### Did the directory fix cost time?

In the six-round comparison, 0.70 processed 171.6 and 482.0 pages/s on the two WCXB mixed groups. It retained 29.4 and 10.0 MiB. The revised reader ran slower on the 253 pages and slightly faster on the 102 pages, with higher retained memory on the smaller group.

We compared 0.70, the endnote reader and the corrected reader separately. We ran all six worker orders twice after warmup. We checked the output and status of every page. Each value below is the median of the 12 ratios of corrected time to release time. Above 1 means the revised reader took longer.

| Other work on this host | Time ratio on 253 pages | Faster rounds | Time ratio on 102 pages | Faster rounds |
| --- | ---: | ---: | ---: | ---: |
| [Compilation and comparisons](panel_timing.json) | 1.102 | 4/12 | 0.996 | 6/12 |
| [Article comparison](panel_repeat.json) | 1.053 | 5/12 | 1.018 | 5/12 |
| [After other readers stopped](panel_quiet.json) | 0.977 | 8/12 | 1.032 | 5/12 |

With the other readers closed, the revised build processed 361.8 pages/s on 253 pages and 627.4 pages/s on 102. The release processed 358.6 and 634.3. Retained PSS rose from 31.1 to 31.3 MiB and from 10.3 to 10.6 MiB. **The smaller sample still showed a slowdown against 0.70.** The larger sample changed order between runs.

The [first endnote comparison](supplement_timing.json) and [repeat](supplement_repeat.json) also show why a single rate can mislead. On 253 pages, the endnote reader went from 143.3 to 192.0 pages/s. The release moved from 187.8 to 184.7.

## How do the same tools handle other tasks?

The [five local tasks](competition-panels.json) and [100-page link batch](links-panels.json) use generated fixtures. Each time is the median in milliseconds for the task. The CLI starts a process. Python packages run in memory. For the four product links, Spider also fetches pages from the local test server while Scrapy extracts destinations. These timings include different work.

| Task | Spider | Other tool | Correct results |
| --- | ---: | --- | --- |
| 1,000 ordered titles | 3.72 ms for rows, 3.67 ms for values | lxml 6.2.1 took 4.44 ms and Scrapling 0.5.4 took 5.62 ms | All 1,000 in every mode |
| Four product links | 10.31 ms | Scrapy 2.20.0 took 0.51 ms | Both 4/4 |
| Link lists on 100 saved pages | 14.40 ms in one batch | Scrapy took 93.23 ms | Both 100/100 |
| Article metadata | 6.30 ms in one batch, 25.23 ms separately | Trafilatura took 6.46 ms | Spider 16/16, Trafilatura 14/16 |
| Sitemap cases | 7.36 ms | Scrapy took 21.78 ms | Both 7/7 |
| Rendered tables | 8.34 ms in one batch, 95.62 ms separately | markdownify 1.2.4 took 19.41 ms | Spider 12/12, markdownify 8/12 |

The metadata times were close. In the [earlier run](competition-supplements.json), Trafilatura took 2.41 ms and the Spider batch took 4.28 ms. Spider got all 16 fields right in both runs. Trafilatura got 14. The [earlier link batch](links-supplements.json) also favored Spider, 5.27 ms versus 46.31 ms for Scrapy.

Use [batch input](../../examples/README.md) when you have many files. Check output order and keep each file’s status. Speed alone can hide a missed link or field.

## Check the measurements

The release and the three experimental builds report `spider 0.70.0`. Identify the builds by the executable hashes below. From the repository root, use Python 3.12 for these offline checks.

```sh
d=benchmarks/reader_examples
python3 -IBS "$d/paired.py" --build a989485183382dcf6327206ee5906d87dd64ccec125225f98150d05cea153343 --file "$d/directory.json"
python3 -IBS "$d/paired.py" --build d2abb3334b2eff51bebc9b4a426499743f3da244ac91c474cb464ecf1dc56af3 --file "$d/supplements.json"
python3 -IBS "$d/paired.py" --build 168886620471009176a9afae28293b9becbed40940d7d2b0569f92005a13323a --file "$d/panels.json"
python3 -IBS "$d/changes.py" "$d/terms.json" "$d/panels.json" --articles --pages
python3 -IBS "$d/changes.py" "$d/terms.json" "$d/panels.json" --pages
python3 -IBS "$d/test_cards.py"
python3 -IBS "$d/test_focus_timing.py"
python3 -IBS "$d/focus_timing.py" --supplements
python3 -IBS "$d/focus_timing.py" --panels
```

### Read the results from an agent

Add `--json` to the verification command for a single JSON object on stdout. Progress goes to stderr. Check the exit status before reading any scores.

```sh
d=benchmarks/reader_examples
python3 -IBS "$d/paired.py" --build 168886620471009176a9afae28293b9becbed40940d7d2b0569f92005a13323a --file "$d/panels.json" --json
```

Use `summaries.articles.groups.replay150` for the mean of the 150 per-page F1 scores. Use `summaries.replay` for its separate worker timings. That older report pools four-token counts across pages, so its F1 answers a different question. For uncertainty on mixed pages, read `mixed_intervals.mixed_sites.four.site_interval_95` and its `word` counterpart.

### Run a new comparison

For new measurements, [prepare the licensed inputs and run all six comparisons](../wcxb/boundaries/#run-the-readers-again). Use the release for `BEFORE` and the revised build for `AFTER`. For the last timing comparison, set `NOTES` to the [endnote reader](https://github.com/mstuart/blood-spider/commit/86eb9b2bdb9618ee8165a4150e9e5c5b375b6786). The three-build comparison requires the exact binaries. To run the feature checks, use the [comparison environment](../competition/#reproduce-a-run) and run `python3 -IB benchmarks/iterations/links.py "$AFTER"` for the batch.

```sh
taskset -c "$CPU" "$py" -B benchmarks/reader_examples/focus_timing.py --panels \
  --wcxb "$WCXB" --readers "$BEFORE" "$NOTES" "$AFTER" \
  --measure "$out/panel_timing.json"
```
