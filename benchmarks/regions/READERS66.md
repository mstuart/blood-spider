# Compare article and mixed-page extraction in Spider 0.66

Use [`article`](../../docs/articles.md) for a single story, [`prose --markdown`](../../docs/query.md#read-the-body-of-a-story) for a story with links, and [`markdown --focus`](../../examples/README.md#compare-readers-on-the-same-page) for a page that mixes directions, tables, and navigation.

**Spider scored higher than Trafilatura 2.4.0 across 775 known articles and on both mixed-page samples.** Trafilatura won the 150-article comparison and returned text on six articles where Spider found no body. Spider had higher throughput and lower median retained memory on all five timed workloads with Trafilatura.

These are development results. We combined the article groups after seeing the results. The small overall lead could reverse on new sites.

## Did the mixed-page result hold up on other sites?

We [screened 253 more pages from 240 sites](../wcxb/mixed_sites/) after freezing the selection rules. With equal weight per site, Spider scored 0.7846 word F1 and 0.7375 four-token F1. Trafilatura scored 0.7833 and 0.7280. The word F1 difference was inconclusive. Equal weight per page put Trafilatura ahead on word F1. Spider lost on products and documentation. Both readers used Markdown.

Spider processed 486.0 pages/s against 21.6 for Trafilatura and retained 30.5 MiB against 85.0 MiB. One Spider reply was empty. Neither worker reported an error. We keep this first comparison separate from the five development workloads below.

## Where did each reader win?

Word F1 penalizes missing and extra words. Four-token F1 also tests whether the words stayed together. Higher is better. Read across a row. Each group uses one Spider mode throughout.

| Pages and Spider mode | Spider word F1 | Trafilatura word F1 | Spider four-token F1 | Trafilatura four-token F1 |
| --- | ---: | ---: | ---: | ---: |
| [330 development articles](../wcxb/guides65/peer66.json) · article | 0.9422 | 0.9413 | 0.9458 | 0.9379 |
| [295 other known articles](../wcxb/guides65/peer66.json) · article | 0.9605 | 0.9442 | 0.9498 | 0.9350 |
| [150 previously evaluated articles](../wcxb/readers64/results66.json) · article | 0.9553 | 0.9681 | 0.9557 | 0.9609 |
| [All 775 articles above](../wcxb/guides65/cohorts66.json) · article | 0.9517 | 0.9476 | 0.9493 | 0.9412 |
| [388 mixed pages](../reader_throughput/all66.json) · prose Markdown | 0.8749 | 0.8623 | 0.8547 | 0.8426 |
| [5,593 mixed pages](focus66.json) · focus Markdown | 0.8465 | 0.8180 | 0.8235 | 0.7907 |

The next table counts pages by word F1. The interval estimates the difference in mean word F1, Spider minus Trafilatura. Negative values favor Trafilatura. No extractor reported an error. We keep errors and empty results in the comparisons.

| Pages | Spider wins | Losses | Ties | Empty Spider / Trafilatura | 95% interval |
| --- | ---: | ---: | ---: | ---: | ---: |
| 330 articles | 137 | 137 | 56 | 5 / 0 | −0.0128 to +0.0128 |
| 295 articles | 144 | 96 | 55 | 0 / 0 | +0.0072 to +0.0269 |
| 150 articles | 66 | 55 | 29 | 1 / 0 | −0.0364 to +0.0053 |
| All 775 articles | 347 | 288 | 140 | 6 / 0 | −0.0039 to +0.0115 |
| 388 mixed pages | 139 | 195 | 54 | 0 / 0 | −0.0064 to +0.0315 |
| 5,593 mixed pages | 2,855 | 2,516 | 222 | 0 / 1 | +0.0223 to +0.0347 |

**Articles.** The [combined report](../wcxb/guides65/cohorts.py) checks that the groups share no article or domain. It scores each article once across 754 domains. Word F1 averages page scores, including a zero for an empty body. Four-token F1 combines mean precision and mean recall. Empty predictions contribute to recall and have undefined precision. We resampled domains 10,000 times for the combined interval. See the [reference labels, scoring rules, and limitations](../wcxb/readers64/#how-we-scored-the-pages). WCXB © 2026 [Murrough Foley](https://github.com/Murrough-Foley/web-content-extraction-benchmark/tree/c039d5ee9f5a3a984a0e167e63aacd04e76e78a9), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). We selected subsets and kept the original references.

**Mixed pages.** WebMainBench supplies Markdown references for 388 pages from 305 sites without article labels. Each page counts equally. Spider lost more pages than it won, but its wins were larger. The 5,593 pages have labeled regions. Each of 4,611 sites counts equally. [The mixed-page intervals](READERS.md#what-did-we-compare) use a normal approximation grouped by site. None of the intervals accounts for tuning on these pages.

## What changed from 0.65?

Three articles improved by word F1. The other 772 scores stayed the same. The [paired article run](../wcxb/guides65/results66.json) shows where Spider traded recall for precision.

| WCXB page | Change in matching words | Change in extra words | Remaining misses |
| --- | ---: | ---: | ---: |
| 0228 | +929 | −525 | 0 |
| 0398 | +2,101 | 0 | 87 |
| 4245 | −3 | −97 | 9 |

The reader can recover a published issue inside a newsletter layout and an older page with a fieldset around the story. It can also collapse identical adjacent desktop and mobile sections. On 4245 this lost three matching words and two matching four-token groups. [Try a guide where the two layouts disagree](../../docs/agents.md#resolve-conflicting-instructions).

On the 330 articles, word F1 rose from 0.9364 to 0.9422 and four-token F1 rose from 0.9405 to 0.9458. Median paired elapsed time fell 14.4% on 330 and 5.6% on 295. Both groups retained less memory in this run.

We ran [12 more pairs per article group](../wcxb/guides65/repeat66.json) after the builds finished. The timing result reversed. Spider 0.66 took 2.0% longer on 330 articles and 1.0% longer on 295 by median paired elapsed time. Worker CPU rose 2.6% and 1.5% respectively. Median retained PSS remained lower. Allow for host variation when estimating capacity.

Neither mixed-page sample changed scores. On the [388-page prose comparison](../reader_throughput/paired66.json), 0.65 finished first in six of ten pairs. Median throughput fell from 380.4 to 336.8 pages/s. The median time ratio of 0.65 to 0.66 was 0.945. Median worker CPU time was 570 ms on both builds.

## How fast were the readers?

Each pair received the same saved HTML in the same order. Speedup is the median of paired elapsed-time ratios. Each rate uses the reader’s median pass duration, except on 388 pages where we report the median of pass rates. Warm runs exclude startup, download, and browser rendering.

| Warm workload | Spider pages/s | Trafilatura pages/s | Speedup | Spider PSS | Trafilatura PSS |
| --- | ---: | ---: | ---: | ---: | ---: |
| [330 articles](../wcxb/guides65/peer66.json) | 508.0 | 26.6 | 18.1× | 13.9 MiB | 47.2 MiB |
| [295 articles](../wcxb/guides65/peer66.json) | 557.5 | 36.4 | 14.9× | 18.7 MiB | 41.8 MiB |
| [150 articles](../wcxb/readers64/results66.json) | 578.3 | 31.0 | 19.9× | 6.3 MiB | 34.6 MiB |
| [388 mixed pages](../reader_throughput/retained66.json) | 311.0 | 18.6 | 16.2× | 46.0 MiB | 134.0 MiB |
| [128 sampled pages from the region study](efficiency66.json) | 864.3 | 36.5 | 24.1× | 10.0 MiB | 37.1 MiB |

Proportional set size (PSS) divides shared memory among the processes using it. We sampled retained memory after processing pages. Peak usage can be higher. Other jobs ran on this Linux host, so the times and shared memory fractions can vary.

The article comparisons sampled one benchmark worker at a time. The 150-article and 388-page memory figures come from separate passes on the same inputs. The 388-page comparison includes the Python client and Spider worker together. The 128-page comparison uses JSON Lines workers on a fixed sample from 128 sites. Both readers ran again on every timed workload. For the full 5,593 pages we reran Spider and reused verified Trafilatura counts. [Run both readers on every mixed page](PROSE.md#check-every-mixed-page-against-both-readers) using the 0.66 binary and `focus66.json`.

### Compare Go Readability 2.1.3

On [150 articles](../wcxb/guides65/go66.json), both native workers returned plain text. Go scored 0.9544 word F1 and 0.9529 four-token F1. Its word F1 was close enough to Spider’s that the domain interval includes zero. Go returned text on the page Spider missed. Spider processed 743.0 pages/s against 83.2 for Go, a 9.0× paired speedup. Spider retained 5.8 MiB against 12.5 MiB.

On [388 mixed pages](../reader_throughput/peer_go/results66.json), Spider returned Markdown and Go returned plain text. The [verified Go counts](../reader_throughput/go62.json) give 0.8680 word F1 and 0.8513 four-token F1. Spider processed 683.0 pages/s against 50.8 for Go, a 13.0× paired speedup. **Go retained less memory**, 22.2 MiB against 28.0 MiB. These native workers exclude the Python client in the previous table.

### Reduce retained memory on Linux

Run a [single worker with 512 KiB thresholds](../../docs/query.md#reduce-worker-memory-on-linux) when retained memory matters more than latency. This setting affects the glibc allocator, so it only applies to compatible Linux builds. It leaves the default reader unchanged.

We [compared four settings](../reader_throughput/peer_go/retention66.json) on glibc 2.41. Each of eight rounds started a fresh Spider process for each setting, rotated the starting order, warmed the worker on all 388 pages, and repeated that order for timing. Every reply matched the saved output digest. The two thresholds control the size at which glibc can allocate a separate mapping and when it may return unused heap space. Setting them disables dynamic threshold adjustment.

| Mapping and trimming thresholds | Pages/s | Median retained PSS | Paired time vs. default |
| --- | ---: | ---: | ---: |
| Default | 817.6 | 28.1 MiB | 1.000× |
| 128 KiB | 659.8 | 9.7 MiB | 1.232× |
| 512 KiB | 727.5 | 9.8 MiB | 1.109× |
| 1 MiB | 695.4 | 10.2 MiB | 1.152× |

The 512 KiB setting reduced retained PSS by 63.7% to 66.2% across the eight rounds. It took longer in seven. We chose this setting after reviewing the table and [ran four new pairs with Go](../reader_throughput/peer_go/trim66.json). Spider retained 10.0 MiB against Go’s 21.4 MiB. It processed 633.7 pages/s against 62.9 for Go, a 10.0× paired speedup. Only Spider used the allocator override. Both native workers kept their original output formats. This measures the same development pages and cannot predict peak use or other systems.

## Verify the reports

Run these commands from the repository root with Python 3.12. They check the saved scores, hashes, and timing summaries without downloading any pages. They cannot reproduce host conditions.

```sh
a=benchmarks/reader_throughput
r=benchmarks/regions
c=benchmarks/wcxb/readers64
g=benchmarks/wcxb/guides65
python3 -IBS "$g/replay.py" --pair 65-66 --verify "$g/results66.json"
python3 -IBS "$g/peer.py" --pair 65-66 --reference "$g/results66.json" --verify "$g/peer66.json"
python3 -IBS "$c/compare.py" --verify "$c/results66.json"
python3 -IBS "$g/go_peer.py" --reference "$c/results66.json" --verify "$g/go66.json"
python3 -IBS "$a/mixed.py" --pair 65-66 --verify "$a/mixed66.json"
python3 -IBS "$a/paired.py" --mixed "$a/mixed66.json" --pair 65-66 --verify "$a/paired66.json"
python3 -IBS "$r/development.py" --focus --verify "$r/focus66.json"
python3 -IBS "$r/compare_development.py" "$r/focus65.json" "$r/focus66.json"
python3 -IBS "$r/efficiency.py" --focus --reference "$r/focus66.json" --verify "$r/efficiency66.json"
python3 -IBS "$a/protocol.py" --all-known --prose --verify "$a/all66.json"
python3 -IBS "$r/compare_readers.py" "$a/all66.json" "$r/focus66.json"
python3 -IBS "$a/footprint.py" --report "$a/all66.json" --verify "$a/retained66.json"
python3 -IBS "$a/peer_go/compare.py" --reference "$a/all66.json" --verify "$a/peer_go/results66.json"
python3 -IBS "$g/test_cohorts.py"
python3 -IBS "$g/cohorts.py" --verify "$g/cohorts66.json"
python3 -IBS "$g/repeat.py" --pair 65-66 --reference "$g/results66.json" --verify "$g/repeat66.json"
python3 -IBS "$a/peer_go/test_retention.py"
python3 -IBS "$a/peer_go/retention.py" --reference "$a/all66.json" --verify "$a/peer_go/retention66.json"
python3 -IBS "$a/peer_go/compare.py" --trim --reference "$a/all66.json" --verify "$a/peer_go/trim66.json"
```

## Measure a local build

Use the [pinned WCXB checkout and Python environment](../wcxb/guides65/) in `$work`. Keep the inputs and raw reader output outside Git. Use the same 0.66 executable in every run. Set `CPU` to one available logical CPU. Keep `g` from the verification commands above.

```sh
taskset -c "$CPU" python3 -IBS "$g/replay.py" --pair 65-66 \
  --measure "$work/results66.json" --previous ./spider-0.65.0 \
  --candidate ./spider --wcxb "$work/wcxb"
taskset -c "$CPU" "$py" -IB "$g/peer.py" --pair 65-66 \
  --reference "$work/results66.json" --measure "$work/peer66.json" \
  --spider ./spider --wcxb "$work/wcxb"
taskset -c "$CPU" python3 -IBS "$g/repeat.py" --pair 65-66 \
  --measure "$work/repeat66.json" --reference "$work/results66.json" \
  --previous ./spider-0.65.0 --candidate ./spider --wcxb "$work/wcxb"
```

[Run the 150-article comparison](../wcxb/readers64/#verify-or-rerun) once for each executable. Save the two reports as `150-old.json` and `150-new.json` in the same directory. Combine the reports only after all runs finish.

```sh
python3 -IBS "$g/cohorts.py" --directory "$work" \
  --previous "$work/150-old.json" --reference "$work/150-new.json" \
  --write "$work/summary.json"
```

Use the matching 150-page report for [Go on articles](../wcxb/guides65/GO.md). For [WebMainBench](READERS.md#run-the-comparison-again), pass `--pair 65-66` to the two-version prose scripts. Use the new 388-page report as the reference for [Go on mixed pages](../reader_throughput/peer_go/).


With the licensed WebMainBench Markdown sample in `$corpus`, the [Go worker](../reader_throughput/peer_go/#run-the-comparison) at `$work/worker`, and the new 388-page prose reference at `$work/all66.json`, run the following on Linux with glibc.

```sh
taskset -c "$CPU" "$py" -B "$a/mixed.py" --pair 65-66 --baseline ./spider-0.65.0 \
  --spider ./spider --corpus "$corpus" --measure "$work/mixed66.json"
taskset -c "$CPU" "$py" -B "$a/paired.py" --pair 65-66 --baseline ./spider-0.65.0 \
  --spider ./spider --corpus "$corpus" --worker-cpu --mixed "$work/mixed66.json" \
  --measure "$work/paired66.json"
taskset -c "$CPU" "$py" -B "$a/peer_go/retention.py" --reference "$work/all66.json" \
  --spider ./spider --corpus "$corpus" --measure "$work/retention66.json"
taskset -c "$CPU" "$py" -B "$a/peer_go/compare.py" --trim --reference "$work/all66.json" \
  --spider ./spider --go "$work/worker" --corpus "$corpus" --measure "$work/trim66.json"
```
