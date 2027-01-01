# Compare resident Python Markdown readers

For 0.70, [compare four paired trials](FRAMES70.md) on 388 pages. Check how much CPU and memory each change saved or cost.

For 0.64, [compare labeled articles and mixed layouts](../regions/READERS64.md). See the paired results for Spider, Trafilatura, and Go Readability.

For 0.63, [check the prose and focus replays](../regions/PROSE.md).

For 0.62, [compare the prose and focus readers](../regions/READERS.md). The report covers text overlap, paired timings, retained memory and page-level regressions.

Measure how quickly a Python application can turn saved HTML into main-content Markdown, and how much of the reference text each reader recovers. We started with 97 mixed pages from 84 sites and [repeated the test on all 388 pages](#how-quickly-did-both-readers-process-all-388-pages) from 305 sites in the [known WebMainBench groups](../webmain/). These pages have already been used for development. The source has no article labels. Results apply to these inputs, reader settings and host.

## What happened on these pages

Across [six paired rounds](results.json), Spider 0.38 finished first in all six. The median ratio of Trafilatura time to Spider time was 13.97. Spider rejected one page and recovered fewer reference words overall. All 97 attempts count in every round and in the quality scores.

| Warm Python reader | Median attempts/s | Returned Markdown | Word F1 | Four-token F1 |
| --- | ---: | ---: | ---: | ---: |
| Spider 0.38, main Markdown | 386.25 | 96 of 97 | 0.8132 | 0.7916 |
| Trafilatura 2.4.0, Markdown | 27.04 | 97 of 97 | 0.8275 | 0.8091 |

The rejected page contained 2,916,924 HTML bytes. Its 3,053,429-byte JSON string fit the 4 MiB frame, but the default reader stopped at the 2 MiB HTML limit. The session returned `limit`. For a saved page that size, use `spider markdown page.html --main --large-file`. This comparison measures warm calls on one machine and includes the time to reject the large page. It does not measure fetching, cold starts or processing a full archive.

## Can the worker process all 97?

Yes. In the [0.39 repeat with `--large-file`](large.json), both readers returned Markdown on all 97 pages. The previous 96 successful Spider outputs and all 97 Trafilatura outputs matched their earlier hashes. On the 2,916,924-byte page, Spider recovered 103,264 reference words and Trafilatura recovered 79. This one page explains the entire change in Spider's mean score.

| Warm Python reader | Median pages/s | Word F1 | Four-token F1 |
| --- | ---: | ---: | ---: |
| Spider 0.39, main Markdown with larger inputs | 268.63 | 0.8229 | 0.8011 |
| Trafilatura 2.4.0, Markdown | 24.83 | 0.8275 | 0.8091 |

Spider finished sooner in each of six pairs. The median paired time ratio was 12.02. Trafilatura still led on both mean text scores. Spider took 305 to 663 ms per round, so the absolute rates varied considerably. These are separate experiments on a shared host with different workloads on the largest page. Use the within-run comparison when choosing a reader.

## Should I use the article reader for mixed pages?

Use `markdown_session(main=True, large_file=True)` when you need a result from a mix of layouts. If you want just the paragraphs in a story, try `prose_session(markdown=True, large_file=True)` and check for empty or rejected pages.

Here is the [0.45 article run](prose.json) on the same 97 inputs. Both Python readers stayed open. Spider completed all six rounds faster, with a median paired time ratio of 9.03. The timings include four empty replies and one `limit` response on every pass. Trafilatura returned text on those five pages and had higher average overlap.

| Warm Python reader | Median attempts/s | Returned Markdown | Word F1 | Four-word F1 |
| --- | ---: | ---: | ---: | ---: |
| Spider 0.45, article Markdown | 266.25 | 92 of 97 | 0.7619 | 0.7382 |
| Trafilatura 2.4.0, Markdown | 27.56 | 97 of 97 | 0.8275 | 0.8091 |

A single page with deeply repeated emphasis hit the Markdown depth limit despite containing only 87,975 bytes of HTML. On that page the text reader returned a body. Main Markdown returned output on all five problem pages in a separate check. No fallback ran in the timed loops. The shared host hit its CPU quota during this run. Compare each pair within a run and include the cost of any retries in your own workload.

## What happened to the rejected page?

In the [0.46 repeat](prose46.json), Spider removed repeated emphasis in a deeply nested paragraph and returned 2,398 words on that page. Of those, 2,172 matched the 2,184 reference words. All 96 other Spider results and all 97 Trafilatura results matched the previous digests and statuses. The four empty replies were on pages where a form wrapped the story.

| Warm Python reader | Median attempts/s | Returned Markdown | Word F1 | Four-word F1 |
| --- | ---: | ---: | ---: | ---: |
| Spider 0.46, article Markdown | 433.50 | 93 of 97 | 0.7716 | 0.7479 |
| Trafilatura 2.4.0, Markdown | 25.75 | 97 of 97 | 0.8275 | 0.8091 |

We pinned both readers to one logical CPU on the same shared host for this repeat. Spider finished first in six pairs. The median of the paired elapsed-time ratios was 17.46. The earlier run used the default CPU affinity, and both runs experienced CPU throttling. The difference in rates between runs cannot establish a speedup between releases.

## How often did the form fallback help?

[Spider 0.47](prose47.json) recovered three of the four empty articles in the 97-page sample. The three added 10,733 reference matches and 88 extra words. The fourth page had two forms. All other results matched 0.46, including whitespace.

We checked for changes beyond the pages that motivated the fix. The [388-page comparison](mixed47.json) includes the same 97 inputs plus all 291 other pages in the known development groups. It uses both Spider builds and the archived Trafilatura Markdown results. Each cell shows the number of nonempty outputs followed by mean word F1. Each page has equal weight, including misses.

| Development pages | Spider 0.46 | Spider 0.47 | Trafilatura 2.4.0 |
| --- | ---: | ---: | ---: |
| Timed sample, 97 | 93 / 0.7716 | 96 / 0.8006 | 97 / 0.8275 |
| Remaining 291 | 284 / 0.8345 | 284 / 0.8345 | 291 / 0.8739 |
| All 388 on 305 sites | 377 / 0.8188 | 380 / 0.8260 | 388 / 0.8623 |

All three gains came from the sample we inspected. No other page changed. Mean four-word F1 across all 388 rose from 0.7975 to 0.8047. Trafilatura scored 0.8426. On word F1, Spider won 125 times, lost 212 times and tied 51 times against Trafilatura. Five pages still returned no story. Three hit the Markdown depth limit. All 1,987 [news](../daniel/LAYOUTS.md) and 13 [technical](../technical/) development pages matched the previous results.

For the timed sample, median throughput was 461.07 attempts/s for Spider and 24.23 for Trafilatura. Spider finished first in all six pairs, with a median paired elapsed-time ratio of 19.66. We pinned both readers to logical CPU 2. CPU quota counters recorded no throttling during this repeat. The [sample check](check_sample.py) matches every timed output to the larger comparison. Scores on the 97-page sample do not predict performance or accuracy elsewhere.

## Did deeper pages need a different fix?

The original 97 pages missed three depth errors. In the [0.48 comparison](mixed48.json), each of those pages had many layers of `span` or `font` tags. Removing unnecessary formatting inside deep blocks restored 1,412 of 1,419 reference words. The results included 90 extra words. All three pages came from the additional 291 pages we inspected after the first run. No other Spider output or status changed. This is a development result.

| All 388 pages | Returned Markdown | Empty | Error | Word F1 | Four-word F1 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Spider 0.47 | 380 | 5 | 3 | 0.8260 | 0.8047 |
| Spider 0.48 | 383 | 5 | 0 | 0.8335 | 0.8122 |
| Trafilatura 2.4.0 | 388 | 0 | 0 | 0.8623 | 0.8426 |

Spider 0.48 scored higher than Trafilatura on 127 pages, lower on 209 and tied on 52 by word F1. A nonempty reply can still miss an important passage. Inspect a few pages before processing a new site.

## Which forms and blog posts did the reader recover?

[Spider 0.49](mixed49.json) returned Markdown on **387 of 388** pages, up from 383. All four changes came from the 291 pages outside the original sample. Every other Spider result and status stayed the same. We inspected the misses before developing these rules.

| All 388 pages | Returned Markdown | Empty | Error | Word F1 | Four-word F1 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Spider 0.48 | 383 | 5 | 0 | 0.8335 | 0.8122 |
| Spider 0.49 | 387 | 1 | 0 | 0.8417 | 0.8203 |
| Trafilatura 2.4.0 | 388 | 0 | 0 | 0.8623 | 0.8426 |

Spider scored higher than Trafilatura on 128 pages, lower on 207 and tied on 53 by word F1. Look at what changed before deciding whether a saved page needs a selector.

| Recovered content | Reference words | Words matched | Extra words |
| --- | ---: | ---: | ---: |
| Article with a section name in its body marker | 619 | 613 | 0 |
| Main column beside search and poll controls | 947 | 945 | 10 |
| Long paragraph with line breaks under a heading | 231 | 231 | 0 |
| Blog post with embedded social posts | 1,510 | 159 | 0 |

The blog reference includes reader replies. Spider kept the post and excluded the replies, giving word F1 of only 0.1905. For a discussion archive, collect comments separately.

The remaining empty result was a product page with multiple forms. A [CSS query for the description](../../docs/query.md#read-the-body-of-a-story) returned three paragraphs. All 316 words matched the 407-word reference. This manual selection does not count as a successful article in the scores.

## How quickly did both readers process all 388 pages?

[Six paired rounds](all48.json) on CPU 2 used the same large-file article settings as the 97-page test. Spider processed a median of **413.75 attempts per second** and Trafilatura processed **19.18**. Spider finished first in all six rounds. The median of the paired time ratios was 20.96. The rates include all five empty replies. Each of the 388 Spider outputs and statuses matched the comparison above. All 388 Trafilatura replies matched the archive.

The two samples have different page sizes and content. Comparing the rates across samples cannot tell you whether an upgrade will speed up your workload. The shared host recorded 323 additional CPU throttling events during the measurement, including setup and scoring. These timings cover warm conversions on saved HTML. They exclude network requests and retries.

## Did 0.49 slow down the article reader?

The separate runs with Trafilatura showed a drop from 414 to 311 Spider attempts per second. To check that difference, we ran [both Spider builds side by side](paired49.json) on CPU 2. We warmed a Python session for each build and used the same 388 inputs in each of ten pairs. Each pair had a new page order. The two builds alternated which ran first. Each call included submission and the reply. We verified every status and output hash against [the quality run](mixed49.json) outside the timer.

Spider 0.49 finished first in nine pairs. Median rates were 251.54 attempts per second for 0.48 and 282.75 for 0.49. The median paired ratio of 0.48 time to 0.49 time was 1.15. The earlier drop did not repeat. Host throttling affected every measured pass. Rates ranged from 182 to 338 attempts per second for 0.48 and 229 to 378 for 0.49. Rerun on your own hardware before estimating a speedup.

The [0.49 run](all49.json) repeated the 388-page test on the same CPU. Spider finished first in 6 of six rounds. Median rates were 311.24 attempts per second for Spider and 19.59 for Trafilatura, including the empty Spider result. The median paired time ratio was 17.60. The host recorded 697 additional CPU throttling events. Both readers' rates can vary with background load, so compare them within a run.

## What did article tables change?

[Spider 0.50](mixed50.json) improved two of the 388 known pages on both word and four-word F1. The other 386 results matched 0.49. The scores include the empty product page. These are development scores. The table cases were known during development.

| Markdown reader | Nonempty pages | Word F1 | Four-word F1 |
| --- | ---: | ---: | ---: |
| Spider 0.49 | 387 | 0.8417 | 0.8203 |
| Spider 0.50 | 387 | 0.8445 | 0.8234 |
| Trafilatura 2.4.0 | 388 | 0.8623 | 0.8426 |

On the longest changed page, the number of matching words rose from 3,516 to 129,090 out of 129,114. Trafilatura matched the same number. On the other improved page Spider matched 490 of 493 words, with 30 extra words. Trafilatura matched all 493 without adding words. On a third page a preview contained source code with numbered lines. Spider left its result unchanged, at 344 matching words out of 521. Trafilatura matched 507. The [generated table comparison](../prose_tables/) checks whether each reading is still associated with the correct row.

[Ten alternating pairs](paired50.json) compared both Spider versions on one logical CPU. The median rates were 461.00 attempts per second for 0.49 and 411.38 for 0.50. Version 0.50 finished first in 4 of ten pairs. The median ratio of 0.49 time to 0.50 time was 0.930. A ratio below one means the new reader took longer. The older reader skipped large parts of the longest table.

In [six separate pairs against Trafilatura](all50.json), Spider finished first in 6 rounds at a median 357.74 attempts per second, compared with 18.34 for Trafilatura. The paired median time ratio was 19.49. Both readers ran in a shared environment that recorded 636 CPU throttling events during this run. Compare the readers within each experiment. Raw rates across runs include variation in available CPU time.

## Did the listing reader change ordinary pages?

All [388 paired results](mixed52.json) matched 0.50. The separate [numbered listing test](../numbered_code/) includes four files and two controls. Use that test to check exact indentation.

In [six warm pairs](all52.json) on one logical CPU, Spider 0.52 finished first six times. The median ratio of Trafilatura time to Spider time was 14.46. The empty Spider reply counts toward throughput and accuracy.

| Reader | Median attempts/s | Returned Markdown | Word F1 | Four-token F1 |
| --- | ---: | ---: | ---: | ---: |
| Spider 0.52 | 209.46 | 387 of 388 | 0.8445 | 0.8234 |
| Trafilatura 2.4.0 | 15.46 | 388 of 388 | 0.8623 | 0.8426 |

We saw no consistent speed advantage between Spider versions. In [ten alternating pairs](paired52.json), 0.52 finished first three times and processed a median 333.58 attempts/s against 395.70 for 0.50. In a [second run](cpu52.json) it finished first six times, at 417.24 against 383.02. Shared host load can change wall times. The repeat also sampled CPU time in each native worker, excluding the Python caller. Median worker time per pass was 520 ms for 0.52 and 560 ms for 0.50. Use `--worker-cpu` with `paired.py` on Linux to collect this diagnostic.

## Which pages improved in 0.53?

On [388 known pages from 305 sites](mixed53.json), 0.53 improved both word and four-token F1 on three pages. The other 385 results stayed the same. Compared with Trafilatura 2.4.0 on word F1, Spider led on 130 pages, trailed on 204 and tied on 54. These are development results. The 0.53 reader returned one empty answer. We counted it as zero.

The IDs below are the first eight characters of the page keys in the report. The scores measure word overlap. Check [code formatting separately](../numbered_code/#what-changes-with-highlighting).

| Page | Reference words | Spider 0.52 | Spider 0.53 | Trafilatura |
| --- | ---: | ---: | ---: | ---: |
| `7f62951a` | 15,178 | 0.0013 | 0.9829 | 0.9790 |
| `059e6aea` | 8,020 | 0.0302 | 0.7952 | 0.7896 |
| `261200d1` | 521 | 0.7636 | 0.8771 | 0.9835 |

One long page went from ten extracted words to 15,162. On the shortest of these three pages, Trafilatura still retrieved 507 of 521 reference words against Spider's 439. Scores stayed unchanged on the separate [191 publisher pages](../publishers/layouts53.json), [1,171 earlier news pages](../daniel/layouts53.json) and [625 Russian news pages](../ispras/layouts53.json).

In [ten alternating pairs](paired53.json), each Spider version finished first five times. Median rates were 297.17 attempts/s for 0.52 and 309.29 for 0.53. The median ratio of 0.52 time to 0.53 time was 1.000. Treat the speed difference as inconclusive.

In [six separate warm pairs](all53.json), Spider finished first six times. The median paired time ratio was 18.74. Each attempted page counts, including the empty response. The retained memory readings come from [four fresh pairs](retained53.json) on the same host.

| Reader | Median attempts/s | Word F1 | Four-token F1 |
| --- | ---: | ---: | ---: |
| Spider 0.53 | 304.47 | 0.8493 | 0.8279 |
| Trafilatura 2.4.0 | 15.92 | 0.8623 | 0.8426 |

## How much did table wrappers affect the score?

The [0.54 comparison](mixed54.json) uses default prose Markdown without the title flag on the same 388 pages. Two outputs improved and 386 stayed unchanged. Mean word F1 rose from 0.8493 to 0.8504. Four-token F1 rose from 0.8279 to 0.8294. One page still returned no text. Trafilatura returned text on all 388 and led on both scores.

| Page | Word F1 in 0.53 | Word F1 in 0.54 | Trafilatura |
| --- | ---: | ---: | ---: |
| `8cfa1429` | 0.6603 | 0.9063 | 0.9742 |
| `a1c3d043` | 0.8000 | 0.9820 | 0.9288 |

Interpret the second gain cautiously. A custom element in the annotated dataset surrounds the table values. Accepting a simple wrapper makes the reader more tolerant of the saved HTML. This example gives no evidence of a gain on the original site. Counting only the first change would raise the 388-page mean by 0.0006.

Check [linked lists, source code and tables](../block_placement/) separately to see which links survive, where the reader puts them and how including the headline affects the score.

On the [191 publisher pages](../publishers/layouts54.json), [1,171 older news articles](../daniel/layouts54.json) and [625 Russian articles](../ispras/layouts54.json), every saved row matched 0.53.

In [ten alternating pairs](paired54.json), Spider 0.54 finished first six times and lost four. Median wall rates were 306.08 attempts/s for 0.53 and 326.18 for 0.54. The median paired time ratio was 1.042. The worker alone used 560 and 545 ms of CPU time per batch, respectively. Neither measure establishes a consistent speedup.

For [six timed pairs with Trafilatura](all54.json), both readers used one logical CPU. Spider finished first in all six. The median ratio of Trafilatura time to Spider time was 18.87. The timing includes the one empty Spider result. [Four separate pairs](retained54.json) measured retained memory after the same input.

| Reader | Median attempts/s | Word F1 | Four-token F1 |
| --- | ---: | ---: | ---: |
| Spider 0.54 | 285.94 | 0.8504 | 0.8294 |
| Trafilatura 2.4.0 | 16.15 | 0.8623 | 0.8426 |

## Which pages changed in 0.56?

[The paired outputs](mixed56.json) compare the last measured reader, 0.54, with 0.56. Both ran `batch prose --markdown --large-file` without adding titles. Version 0.55 changed saved selectors and networking, so the comparison skips that release. These 388 pages from 305 sites informed development. They can show regressions but cannot predict accuracy on unfamiliar sites.

All three changed pages improved on word F1 and four-token F1. The table shows word F1. The other 385 scores stayed the same.

| Page | What the reader recovered | Spider 0.54 | Spider 0.56 | Trafilatura |
| --- | --- | ---: | ---: | ---: |
| `03166403` | A single forum post after an attachment, replacing an author line | 0.0000 | 0.9711 | 0.8796 |
| `6a871b12` | A description tab on a product page with a separate search form | 0.0000 | 0.8741 | 0.9628 |
| `745ae44f` | Long passages in an older article with inline formatting | 0.4590 | 0.9150 | 0.9798 |

Both readers returned Markdown for every page. Full coverage still leaves omissions. For example, Spider matched 316 of 407 reference words on the product page and Trafilatura matched 401. Across 388 pages, Spider had higher word F1 on 132, lower on 202 and tied on 54. [Choose a narrower selector](../../docs/query.md#check-which-paragraphs-spider-kept) when a particular field matters.

All saved observations stayed the same as 0.54 on [191 publisher pages](../publishers/layouts56.json), [1,171 older articles](../daniel/layouts56.json) and [625 Russian articles](../ispras/layouts56.json).

In [ten alternating pairs](paired56.json), 0.56 finished first six times. Median rates were 246.02 attempts/s for 0.54 and 389.53 for 0.56. The median paired time ratio was 1.314. Worker CPU time favored each build in five pairs. Treat the wall-time lead on this shared machine as inconclusive.

In a [separate comparison with Trafilatura](all56.json) on one logical CPU, Spider finished first in 6 of six pairs. The median paired ratio of Trafilatura time to Spider time was 17.75. The [retained memory comparison](retained56.json) used four fresh pairs on the same input.

| Reader | Median attempts/s | Word F1 | Four-token F1 |
| --- | ---: | ---: | ---: |
| Spider 0.56 | 311.36 | 0.8563 | 0.8354 |
| Trafilatura 2.4.0 | 16.98 | 0.8623 | 0.8426 |

## How does 0.61 compare with Trafilatura?

Both readers returned Markdown on all 388 known pages from 305 sites. The [six paired rounds](all61.json) used warm Python readers on the same logical CPU. Spider used `prose --markdown --large-file` without a title. Each reader produced the same output on each page as in the [0.56 comparison](all56.json). None of the new layout rules changed this sample.

| Reader | Median pages/s | Word F1 | Four-token F1 |
| --- | ---: | ---: | ---: |
| Spider 0.61 | 277.93 | 0.8563 | 0.8354 |
| Trafilatura 2.4.0 | 13.43 | 0.8623 | 0.8426 |

Spider finished first in all six pairs. The median ratio of Trafilatura time to Spider time was 21.47. Trafilatura matched more reference text on average.

The [earlier 0.61 build](before61.json) reached 413.86 pages/s against 23.50 for Trafilatura, with a paired ratio of 17.43. Both readers slowed down on the final run. Other work, including release checks, ran concurrently on this shared host. Compare the two readers within each run. These numbers can't establish a speedup from upgrading Spider. The [three-build test](../xpath_spacing/README.md#what-did-the-optimization-change) measures the parser change directly.

Across four fresh pairs, Spider retained 51.7 MiB after its second pass, including the Python client and worker. Trafilatura retained 130.5 MiB. These medians use proportional set size (PSS), which divides shared memory among the processes using it. They exclude the controller and miss temporary peaks. In the earlier run, Spider retained 54.6 MiB and Trafilatura retained 134.7 MiB. [Compare the snapshots](#how-much-memory-stayed-resident) before budgeting memory for a worker.

For the larger set of 5,593 mixed pages, [compare the article reader with main Markdown](../prose_regions/README.md#retry-empty-results-in-061). The two studies use different pages and aggregation rules.

Follow the [environment setup](#repeat-or-check-a-run) and set `CPU` to an available logical CPU on Linux. The memory check must use the same executable and Python client as the throughput run.

```sh
r=benchmarks/reader_throughput
taskset -c "$CPU" "$py" -B "$r/measure.py" --spider ./spider --corpus "$work/webmain.jsonl" \
  --large-file --prose --all-known --measure "$work/all61-local.json"
taskset -c "$CPU" "$py" -B "$r/footprint.py" --report "$work/all61-local.json" \
  --spider ./spider --corpus "$work/webmain.jsonl" --measure "$work/retained61-local.json"
```

To check the [recorded memory samples](retained61.json) and paired comparison with the standard library, run these commands.

```sh
r=benchmarks/reader_throughput
python3 -IBS "$r/protocol.py" --prose --all-known --verify "$r/before61.json"
python3 -IBS "$r/footprint.py" --report "$r/before61.json" --verify "$r/before-retained61.json"
python3 -IBS "$r/protocol.py" --prose --all-known --verify "$r/all61.json"
python3 -IBS "$r/footprint.py" --report "$r/all61.json" --verify "$r/retained61.json"
```

## How much memory stayed resident?

The [Linux sampler](footprint.py) starts each reader in a fresh Python process, alternates which runs first across four pairs and sends identical HTML from a separate controller. After the first reply, the warmup and the second pass, the controller reads `smaps_rollup` from each live process. The Spider total includes both Python and its native worker. Neither reader retains the controller's corpus. The sampler checks each status and output digest against the timed report.

Each value below is the median across four fresh processes or process groups, in MiB. Proportional set size (PSS) apportions shared pages among the processes using them. Summed resident set size (RSS) can count shared pages twice. These snapshots describe memory retained between calls. They miss transient peaks.

| Run | Reader | First reply PSS | Warm PSS | Second pass PSS | Second pass RSS |
| --- | --- | ---: | ---: | ---: | ---: |
| [0.45](retained45.json) | Spider | 18.1 | 40.4 | 41.2 | 45.3 |
| 0.45 | Trafilatura | 32.0 | 58.3 | 57.8 | 63.3 |
| [0.46](retained46.json) | Spider | 18.25 | 40.5 | 41.3 | 45.2 |
| 0.46 | Trafilatura | 32.3 | 60.8 | 60.8 | 65.5 |
| [0.47](retained47.json) | Spider | 19.5 | 41.3 | 42.0 | 45.4 |
| 0.47 | Trafilatura | 34.7 | 63.4 | 63.6 | 66.4 |

The [0.48](retained48.json), [0.49](retained49.json), [0.50](retained50.json), [0.52](retained52.json), [0.53](retained53.json), [0.54](retained54.json), [0.56](retained56.json) and [0.61](retained61.json) runs used all 388 pages. Compare them separately from the smaller samples.

| Reader on 388 pages | First reply PSS | Warm PSS | Second pass PSS | Second pass RSS |
| --- | ---: | ---: | ---: | ---: |
| Spider 0.48 | 19.3 | 49.1 | 48.3 | 52.3 |
| Trafilatura 2.4.0 with 0.48 | 31.9 | 129.4 | 100.5 | 106.3 |
| Spider 0.49 | 18.8 | 48.1 | 48.6 | 53.0 |
| Trafilatura 2.4.0 with 0.49 | 33.5 | 131.4 | 110.4 | 115.0 |
| Spider 0.50 | 18.7 | 48.2 | 50.4 | 54.6 |
| Trafilatura 2.4.0 with 0.50 | 32.8 | 98.8 | 62.7 | 67.8 |
| Spider 0.52 | 18.7 | 48.2 | 50.8 | 55.4 |
| Trafilatura 2.4.0 with 0.52 | 33.2 | 129.7 | 133.5 | 138.8 |
| Spider 0.53 | 17.5 | 46.3 | 52.1 | 56.2 |
| Trafilatura 2.4.0 with 0.53 | 32.1 | 129.2 | 128.9 | 135.6 |
| Spider 0.54 | 18.1 | 49.2 | 53.6 | 57.6 |
| Trafilatura 2.4.0 with 0.54 | 32.6 | 130.3 | 126.6 | 131.3 |
| Spider 0.56 | 18.0 | 49.2 | 53.4 | 57.4 |
| Trafilatura 2.4.0 with 0.56 | 31.7 | 129.6 | 129.5 | 135.1 |
| [First 0.61 build](before-retained61.json) | 18.9 | 50.3 | 54.6 | 58.5 |
| Trafilatura 2.4.0 with the first 0.61 build | 32.1 | 131.7 | 134.7 | 138.8 |
| Spider 0.61 | 17.5 | 49.1 | 51.7 | 56.0 |
| Trafilatura 2.4.0 with 0.61 | 32.4 | 129.0 | 130.5 | 135.2 |

Spider retained less memory in these runs. Earlier versions returned text for fewer pages on the 388-page input. Both readers returned all 388 in the 0.56 comparison. A retry with a second reader changes both the memory requirement and the time per page. Background processes and the allocator also affect the samples.

## Repeat or check a run

Start at the repository root. Use a local copy of the [pinned WebMainBench JSONL](../webmain/), a release build of Spider and Python 3.12 with the [existing dependencies](../articles/requirements.txt), markdown-it-py 4.0.0 and mdurl 0.1.2. Set `py` to that interpreter's path. Keep network access disabled. The runner reads local files and passes HTML strings without URLs, JavaScript or browser rendering.

```sh
r=benchmarks/reader_throughput
python3 -IB "$r/test.py"
"$py" -IB "$r/measure.py" --spider ./spider --corpus "$work/webmain.jsonl" \
    --measure "$work/readers.json"
python3 -IB "$r/protocol.py" --verify "$work/readers.json"
"$py" -IB "$r/measure.py" --spider ./spider --corpus "$work/webmain.jsonl" \
    --replay "$work/readers.json"
```

Use a fresh output path. Add `--smoke` to the last three commands for a four-page functional check with two rounds. Keep smoke timings separate. The tests and verifier use only the standard library and checked-in files. The verifier reconstructs sample membership, reader order, output commitments, timing summaries and scores. It cannot authenticate the host or elapsed times. Replay runs both readers once after the startup probe and compares every page's status, token counts, overlaps and output digest. It skips the timed rounds.

To replay the complete comparison with Spider 0.39, run the following commands. Use the same `--large-file` option with `--measure` to record a new run. Older reports omit that option and replay with the default limit.

```sh
python3 -IB "$r/protocol.py" --verify "$r/large.json"
"$py" -IB "$r/measure.py" --spider ./spider --corpus "$work/webmain.jsonl" \
  --large-file --replay "$r/large.json"
```

Use `--prose` for the article reader. Keep the flag for verification and replay. Both commands check the recorded reader mode.

```sh
python3 -IB "$r/protocol.py" --prose --verify "$r/prose.json"
"$py" -IB "$r/measure.py" --spider ./spider --corpus "$work/webmain.jsonl" \
  --prose --large-file --replay "$r/prose.json"
```

For 0.46, replace `prose.json` with `prose46.json`. On Linux, choose an available CPU number and prefix the timed command with `taskset -c` followed by that number. We used CPU 2.

To check the memory reports, run the following commands. The measurement needs the exact binary and Python client recorded for the timing run. When testing another build, create its timing report first with `--measure`, `--prose` and `--large-file`, then pass that new file to `--report`.

```sh
python3 -IBS "$r/test_footprint.py"
python3 -IBS "$r/footprint.py" --report "$r/prose.json" --verify "$r/retained45.json"
python3 -IBS "$r/footprint.py" --report "$r/prose46.json" --verify "$r/retained46.json"
"$py" -IB "$r/footprint.py" --report "$r/prose46.json" --spider ./spider \
  --corpus "$work/webmain.jsonl" --measure "$work/memory.json"
```

Use `prose47.json` and `retained47.json` for the 0.47 checks. To rerun the larger development comparison, keep both executables available. Replay needs the exact builds recorded in the report. To compare your own builds, pass `--measure` and a fresh output path in place of `--replay` and its file.

```sh
python3 -IBS "$r/test_mixed.py"
python3 -IBS "$r/mixed.py" --verify "$r/mixed47.json"
python3 -IBS "$r/check_sample.py"
"$py" -IB "$r/mixed.py" --replay "$r/mixed47.json" \
  --baseline ./spider-0.46 --spider ./spider-0.47 --corpus "$work/webmain.jsonl"
```

To compare later builds, choose the pair that matches your executables. Both scripts accept the local JSONL used above. For exact output replay, keep the two executables and the matching Python client.

```sh
python3 -IBS "$r/mixed.py" --pair 47-48 --verify "$r/mixed48.json"
"$py" -IB "$r/mixed.py" --pair 47-48 --replay "$r/mixed48.json" \
  --baseline ./spider-0.47 --spider ./spider-0.48 --corpus "$work/webmain.jsonl"
python3 -IBS "$r/protocol.py" --prose --all-known --verify "$r/all48.json"
"$py" -IB "$r/measure.py" --spider ./spider-0.48 --corpus "$work/webmain.jsonl" \
  --prose --large-file --all-known --replay "$r/all48.json"
python3 -IBS "$r/footprint.py" --report "$r/all48.json" --verify "$r/retained48.json"
python3 -IBS "$r/mixed.py" --pair 48-49 --verify "$r/mixed49.json"
"$py" -IB "$r/mixed.py" --pair 48-49 --replay "$r/mixed49.json" \
  --baseline ./spider-0.48 --spider ./spider-0.49 --corpus "$work/webmain.jsonl"
python3 -IBS "$r/protocol.py" --prose --all-known --verify "$r/all49.json"
"$py" -IB "$r/measure.py" --spider ./spider-0.49 --corpus "$work/webmain.jsonl" \
  --prose --large-file --all-known --replay "$r/all49.json"
python3 -IBS "$r/footprint.py" --report "$r/all49.json" --verify "$r/retained49.json"
python3 -IBS "$r/test_paired.py"
python3 -IBS "$r/paired.py" --mixed "$r/mixed49.json" --pair 48-49 --verify "$r/paired49.json"
taskset -c 2 "$py" -IB "$r/paired.py" --mixed "$r/mixed49.json" --pair 48-49 \
  --baseline ./spider-0.48 --spider ./spider-0.49 --corpus "$work/webmain.jsonl" \
  --measure "$work/pair-48-49.json"
python3 -IBS "$r/mixed.py" --pair 49-50 --verify "$r/mixed50.json"
python3 -IBS "$r/protocol.py" --prose --all-known --verify "$r/all50.json"
python3 -IBS "$r/footprint.py" --report "$r/all50.json" --verify "$r/retained50.json"
python3 -IBS "$r/paired.py" --mixed "$r/mixed50.json" --pair 49-50 --verify "$r/paired50.json"
python3 -IBS "$r/mixed.py" --pair 50-52 --verify "$r/mixed52.json"
python3 -IBS "$r/protocol.py" --prose --all-known --verify "$r/all52.json"
python3 -IBS "$r/footprint.py" --report "$r/all52.json" --verify "$r/retained52.json"
for report in paired52 cpu52; do
  python3 -IBS "$r/paired.py" --mixed "$r/mixed52.json" --pair 50-52 --verify "$r/$report.json"
done
python3 -IBS "$r/mixed.py" --pair 52-53 --verify "$r/mixed53.json"
python3 -IBS "$r/paired.py" --mixed "$r/mixed53.json" --pair 52-53 --verify "$r/paired53.json"
python3 -IBS "$r/protocol.py" --prose --all-known --verify "$r/all53.json"
python3 -IBS "$r/footprint.py" --report "$r/all53.json" --verify "$r/retained53.json"
python3 -IBS "$r/check_sample.py"
```

To time your own builds, repeat the 0.48 and 0.49 comparison above with `--pair 49-50`, the 0.49 baseline and 0.50 candidate. Use new paths for each measured report. The paired timer checks both binaries against the hashes in your mixed report.

## Sample by input size

Check the corpus hash, all 545 page IDs and the input and reference hashes for the 388 known pages before invoking either reader. Count UTF-8 bytes in each Python client's JSON string frame, with `ensure_ascii=False` and excluding the line terminator. The report stores the 388 lengths in ascending order of ID digest. The verifier pins the SHA-256 of this compact JSON array. Every frame fits the 4 MiB limit. Each call sends just one page.

Sort pages by length, breaking ties by ID digest. Divide the sorted pages into adjacent groups of four. In each group take the page with the lowest SHA-256 of `reader-throughput/1/` followed by the lowercase hex ID digest. This keeps a range of page sizes while bounding repeated conversions. We chose one in four after a small runtime pilot. The choice within each group uses no extraction results. The 97 frames total 16,515,803 bytes and the largest is 3,053,429 bytes. With `--all-known`, the runner checks the same 388 sizes and uses every one of the 63,915,343 input bytes. This mode skips the sampling step and rejects `--smoke`.

## Time the calls

Both readers run sequentially in one Python harness. Spider uses the checked-out binding with one `Spider(binary).markdown_session(main=True)` worker and `markdown_many([html])` per page. Trafilatura 2.4.0 uses the imported `extract(html, output_format="markdown", include_comments=False)` function per page.

- Record one observation per reader from import through the first reply on the same page, including worker launch for Spider. Spider goes first. The interpreter is already running, the CLI version has been checked and imports may share cached modules. These are startup observations only.
- Warm both readers on every selected page. Sort by SHA-256 of the decimal round number, a slash and the ID digest. Use round zero for warmup and its first page for startup.
- Run six paired rounds, numbered one through six. Both readers see the same page order within each pair. Spider goes first in odd rounds and second in even rounds. Use wall-clock nanoseconds for each entire loop including Python calls, Spider framing, IPC, decoding and collecting replies. Exclude input preparation, hashing, scoring and shutdown. Check each reply against the warmup output outside the timer.
- Report medians of individual elapsed times and of individual page rates. Compute the Trafilatura time divided by the Spider time within each pair, then take the median. A ratio above one means Spider finished sooner. Rates include all attempted pages. Review failures and accuracy alongside speed. Repeated passes over resident data can benefit from caching and shift with host load.

## Check output and accuracy

Use the original [Markdown text projection and scoring](../webmain/MEASUREMENT.md#score-the-text) for both readers and the references. Average word and consecutive four-token F1 over all sampled pages, weighting each once. Zero-token outputs score zero. Count empty strings, Trafilatura `None` and Spider page errors explicitly. A malformed reply, exception, missing page, changed output or failed session shutdown stops the run. Text overlap does not check links, formatting or table geometry.

For each ID and reader, the row holds predicted token count, word matches, four-token matches, status and SHA-256 of the Markdown including whitespace. Missing values use the digest of the empty string with their own status. Startup and round commitments hash the ordered list of ID, status and Markdown digest triples as compact JSON. The report also counts differences against archived Trafilatura rows and records binary and binding hashes. It contains no source pages, references or reader text.
