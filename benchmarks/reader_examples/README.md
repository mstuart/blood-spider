# When should you retry an empty article?

If a saved page has a headline and byline but no story, try [`article --resolve-streams`](../../docs/articles.md) before fetching the page again. Check the text before you use it. If both reads are empty, [queue the file for review](REVIEW.md).

The [marsh update](../../examples/marsh-update.html) has an empty loading box followed by the story. Our second example splits that box into two siblings, one for the headline and one for the body. The experimental retry recovered all 84 reference words from both layouts. The default reader returned no story for either layout. The retry still rejects placeholders with controls or visible text and stops at 16 empty boxes in total.

[Compare the latest readers](LAYOUTS.md), [check directory results](SUPPLEMENTS.md), [check definition lists](TERMS.md), [compare linked services](CARDS.md) or [review the earlier guide retry](GUIDES.md). The measurements below cover the earlier loading-box change.

On the [larger comparison](#did-the-new-layout-change-results-on-larger-samples), the new layout changed no answers. The retry still recovered one of five empty articles. [Compare Python call costs](#when-should-i-keep-a-python-worker-open) or [verify the results](#check-the-measurements-offline).

For the release checks, [compare 1,018 multilingual pages by language](RELEASE.md) and check which two outputs changed.

## What changed on the examples?

We [recorded the example design](https://github.com/mstuart/blood-spider/commit/d65d391695987d586076b3e7f5b2e5fdae861fad) before changing the loading boxes. We compared three builds using the [same six article layouts and six mixed pages](run.py). The six layouts cover five stories. All examples come from this MIT-licensed project. We designed them to exercise specific behavior, so **use them as regression tests**. They give no estimate of accuracy on new sites.

| Article reader | Word F1 | Four-token F1 | Empty / 6 | Errors |
| --- | ---: | ---: | ---: | ---: |
| [0.70 baseline](base.json) | 0.64286 | 0.64189 | 2 | 0 |
| Baseline with retry | 0.80952 | 0.80856 | 1 | 0 |
| [Profile and reply filters](trial.json) | 0.66667 | 0.66667 | 2 | 0 |
| Filters with retry | 0.83333 | 0.83333 | 1 | 0 |
| [Combined reader](combined.json) | 0.66667 | 0.66667 | 2 | 0 |
| Combined reader with retry | 1.00000 | 1.00000 | 0 | 0 |
| Trafilatura 2.4.0 | 0.94825 | 0.93319 | 0 | 0 |

On the [Friday ferry](../../examples/friday-ferry.html), the profile filter removed 22 extra words and kept all 66 reference words. Only the retry changed on the split layout. **Trafilatura beat the default article reader** in every build.

On six mixed pages, all three builds of `markdown --focus` averaged **0.97353 word F1 and 0.93209 four-token F1**. Trafilatura averaged 0.95851 and 0.90247. Both returned text every time with zero errors.

For each example, the runner takes reference text from the listed CSS selectors, skips deleted text and compares normalized, case-folded tokens. It converts Markdown to text for scoring. It gives every layout one vote and counts empty results and errors as zero. Repeating a layout for timing adds no votes.

### What did the retry cost?

| Combined run | Pages/s | Retained PSS (KiB) |
| --- | ---: | ---: |
| Article | 19,409 | 3,435 |
| Article with retry | 9,127 | 4,007 |
| Trafilatura text | 617 | 28,611 |
| Focused Markdown | 17,617 | 6,542 |
| Trafilatura Markdown | 416 | 28,644 |

Each worker read 16 copies of each layout per round on one logical CPU. After warmup, we rotated worker order across six rounds. We timed each JSON request through the reply, then sampled proportional set size (PSS) at the end of each round. We report the rate from the median round time and median retained memory. PSS shares the cost of common memory between processes, including the two Spider article workers. A single worker can retain more. These small inputs can exaggerate the effect of fixed costs. The retry processed fewer than half as many pages per second as the default here. See the larger comparison below for a different mix of pages.

## Did the new layout change results on larger samples?

We ran the [combined build](https://github.com/mstuart/blood-spider/commit/b9077a4feb998407924172b4fe3adc020cc18585) on 775 articles and 355 mixed pages from Murrough Foley’s [WCXB](../wcxb/) (CC BY 4.0), plus 5,593 mixed pages from OpenDataLab’s [WebMainBench](../webmain/) (Apache 2.0). **Every recorded answer matched the [profile and reply trial](../wcxb/boundaries/).** The split loading boxes helped one local example. We saw no further recovery on these datasets.

These are comparisons on known pages. We used 330 of the 775 articles, the 253-page sample and WebMainBench during development. The other groups also have prior scores. None is an independent evaluation of this reader.

### How often did each reader find the right text?

Each cell gives Spider first, then Trafilatura 2.4.0. We gave each article equal weight. For mixed pages, we averaged each site's page scores, then gave each site equal weight. All page counts include empty answers and errors. Every reader had zero errors.

| Pages | Word F1 | Four-token F1 | Empty | Spider word wins / losses / ties |
| --- | ---: | ---: | ---: | ---: |
| WCXB · all 775 articles | 0.9556 / 0.9476 | 0.9443 / 0.9340 | 5 / 0 | 353 / 284 / 138 |
| Same articles with retry | 0.9569 / 0.9476 | 0.9456 / 0.9340 | 4 / 0 | 353 / 283 / 139 |
| WCXB · 150 of those articles | 0.9553 / 0.9681 | 0.9466 / 0.9575 | 1 / 0 | 66 / 55 / 29 |
| WCXB · 253 mixed pages | 0.7961 / 0.7833 | 0.7492 / 0.7280 | 1 / 0 | 119 / 131 / 3 |
| WCXB · 102 mixed pages | 0.8460 / 0.8133 | 0.8026 / 0.7764 | 0 / 0 | 46 / 56 / 0 |
| WebMainBench · 5,593 mixed pages | 0.8466 / 0.8180 | 0.8236 / 0.7907 | 0 / 1 | 2,858 / 2,511 / 224 |

**Trafilatura led on the 150 articles** and returned text on every WCXB page. It won more pages on both WCXB mixed samples. A larger average gain on the pages Spider won explains how Spider still led on the mean. [Inspect the individual article groups and intervals](../wcxb/boundaries/#articles) or [try the review queue](REVIEW.md).

We recalculated both mixed-page intervals for this build. Each estimate resamples whole sites 10,000 times. Both 95% intervals include zero on both samples. These results leave the order on new sites uncertain.

| WCXB sites | Spider minus Trafilatura, word F1 | Four-token F1 difference | Four-token wins / losses / ties |
| --- | --- | --- | ---: |
| 240 sites · 253 pages | +0.01279 (−0.01157 to +0.03821) | +0.02117 (−0.00440 to +0.04762) | 125 / 125 / 3 |
| 92 sites · 102 pages | +0.03267 (−0.00325 to +0.07351) | +0.02625 (−0.01041 to +0.06722) | 46 / 56 / 0 |

### How fast were the readers?

We reran both workers on the same saved WCXB pages. On WebMainBench, the full accuracy comparison reuses [published Trafilatura results](../regions/READERS69.md#what-changed-on-mixed-pages). We ran both workers on the same 128 pages for timing. We pinned each comparison to one Linux CPU. WCXB used six timed rounds after warmup, WebMainBench four. The rates exclude startup, network requests, browser rendering and scoring.

| Workload | Spider pages/s | Trafilatura pages/s | Spider PSS (MiB) | Trafilatura PSS (MiB) |
| --- | ---: | ---: | ---: | ---: |
| 775 articles | 531.1 | 33.7 | 15.0 | 53.5 |
| Same articles with retry | 566.3 | 33.7 | 15.2 | 53.5 |
| 253 mixed pages | 446.1 | 17.5 | 30.7 | 83.0 |
| 102 mixed pages | 706.1 | 28.1 | 9.1 | 37.0 |
| 128 WebMainBench pages | 793.7 | 32.9 | 10.4 | 40.5 |

The retry finished faster than the default reader in four of six rounds on 775 articles. The [earlier measurement](../wcxb/boundaries/#what-did-extraction-cost) went the other way. Most pages never use the fallback. Treat a difference this small as inconclusive.

Against the 0.70 build in the same run, the combined reader rose from 435.6 to 446.1 pages/s on 253 pages and fell from 754.5 to 706.1 pages/s on 102. It was faster in four of six rounds on the first group and two of six on the second. Retained PSS rose by 564 KiB on the first and fell by 116 KiB on the second.

### What about Go Readability?

On the same 150 articles, Spider averaged 0.95528 word F1 and 0.94655 four-token F1. Go Readability 2.1.3 averaged 0.95436 and 0.94654. These scores give each article one vote. Go returned text for all 150. Spider returned 149. Both had zero errors. The [paired interval for word F1](../wcxb/boundaries/#did-the-reader-choice-matter) includes zero.

In a separate native comparison, Spider finished faster in all four pairs (589.9 vs. 72.8 pages/s) and retained less memory (7.5 vs. 12.8 MiB). [Go used less memory in a previous prose comparison](../regions/READERS70.md#where-did-go-readability-lead).

## When should I keep a Python worker open?

Use [`article_session()`](../../docs/integrations.md#reuse-an-article-worker-in-python) if pages arrive in small groups. You can send each group as soon as it arrives. If all the pages are ready, `article_many()` needs just one call.

The [Python comparison](article_session.py) measures the [new client](https://github.com/mstuart/blood-spider/commit/39529edfdfd9a132e8c37a4ddd4a040999bfc86d) with the combined executable. Each method read 64 small generated HTML pages. We checked all six article fields against expected values after every run. Each method returned the same 56 stories, eight empty articles and zero errors per round.

| Method | Worker starts | Median time for 64 pages | Rounds the session was faster |
| --- | ---: | ---: | ---: |
| One call per page | 64 | 237.91 ms | 12 of 12 |
| One batch | 1 | 5.80 ms | 6 of 12 |
| Eight batches of eight, fresh workers | 8 | 34.20 ms | 12 of 12 |
| Eight batches of eight, one session | 1 | 6.27 ms | — |

Across eight batches, the session took 6.27 ms at the median, down from 34.20 ms with fresh workers. One full batch had the lowest median (5.80 ms). The session and the full batch each finished first in six of their 12 comparisons.

We rotated the order over [12 rounds](session.json) on one CPU using Python 3.12.14. Unlike the warm-reader comparisons above, this timer includes startup, Python decoding and shutdown. There was no delay between groups. Larger documents can change the share of time spent on startup.

## Check the measurements offline

Run these commands from the repository root with Python 3.12. The saved checks require no executable, HTML dataset or network.

```sh
d=benchmarks/reader_examples
python3 -IBS "$d/check.py"
python3 -IBS "$d/test_check.py"
python3 -IBS "$d/test_paired.py"
python3 -IBS "$d/paired.py"
python3 -IBS "$d/article_session.py" --verify "$d/session.json"
```

The [paired report](paired.json) stores new observations, summaries and the digest of each complete report. To avoid duplicating thousands of identical answers, [the verifier](paired.py) reconstructs the reports using the [earlier WCXB rows](../wcxb/boundaries/) and the [WebMainBench replay](../regions/focus69.json). It requires a matching digest for every reconstructed report, then runs each protocol’s score and timing checks. It prints the paired WCXB intervals for both measures.

## Run the readers yourself

For the project examples, prepare a virtual environment on Linux with CPython 3.12.14 and [build the CLI](../../README.md). Install the reader dependencies, then disconnect from the network.

```sh
python3 -m venv /tmp/spider-example-readers
py=/tmp/spider-example-readers/bin/python
"$py" -m pip install -r benchmarks/articles/requirements.txt \
  beautifulsoup4==4.15.0 markdown-it-py==4.0.0 mdurl==0.1.2
```

```sh
d=benchmarks/reader_examples
"$py" -IB "$d/run.py" ./spider > /tmp/reader-examples.log
python3 -IBS "$d/check.py" --live /tmp/reader-examples.log
```

The live check compares the input digests and per-example counts with the combined run. It accepts new timings, memory samples and binary digests. The three measured executables all report `spider 0.70.0`. [Check their SHA-256 digests](check.py) to distinguish the experimental builds from the [baseline](../regions/READERS70.md).

For the licensed workloads, follow the [six measurement commands](../wcxb/boundaries/#run-the-readers-again) with the combined executable as `AFTER`. Keep the same recorded baseline as `BEFORE`. For the Python session measurement, set `CPU` to an available logical CPU and use the Python client from this checkout.

```sh
d=benchmarks/reader_examples
taskset -c "$CPU" python3 -IBS "$d/article_session.py" --spider ./spider > /tmp/article-session.json
python3 -IBS "$d/article_session.py" --verify /tmp/article-session.json
```
