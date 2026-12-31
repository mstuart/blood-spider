# Main text coverage on 4,611 unfamiliar sites

**Trafilatura retained the annotated text more accurately overall.** Spider 0.33.0 averaged 0.7947 word F1 by site and Trafilatura 2.4.0 averaged 0.8180. The difference was −0.0234 with a paired 95% bootstrap interval of −0.0296 to −0.0173. The reader improvements since Spider 0.32 affected only three page scores.

We used all 5,593 pages that passed the [screen](README.md). Both Spider versions returned no text on three pages and failed on three. Trafilatura returned no text on one. All six missing Spider predictions counted as zero. No call timed out. We completed the first scoring run without interruption and [published all rows](https://github.com/mstuart/blood-spider/commit/0448577) before inspecting individual failures.

## Read the scores

Each word can match once per occurrence. F1 balances the fraction of predicted words in the reference with the fraction of reference words recovered. A reader can lose points by adding unrelated words or by omitting material. The four-token score checks sequences of four consecutive tokens. Both range from zero to one. A site contributes the average of its page scores to the primary comparison.

The difference table uses unrounded scores. Higher, lower and tied count pages by word F1. The language, style and difficulty tables give each page equal weight. Peer means Trafilatura. A site can occur in several rows.

| Reader | Word by site | Word by page | Four by site | Four by page | Empty | Error | Timeout | Zero tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Spider 0.33 | 0.7947 | 0.7966 | 0.7713 | 0.7734 | 3 | 3 | 0 | 6 |
| Spider 0.32 | 0.7946 | 0.7966 | 0.7713 | 0.7734 | 3 | 3 | 0 | 6 |
| Trafilatura 2.4 | 0.8180 | 0.8199 | 0.7907 | 0.7930 | 1 | 0 | 0 | 1 |


| Spider 0.33 minus | Site mean | Paired 95% interval | Page mean | Higher | Lower | Tied |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Trafilatura 2.4 | -0.0234 | -0.0296 to -0.0173 | -0.0233 | 1733 | 3627 | 233 |
| Spider 0.32 | +0.000044 | 0 to +0.000103 | +0.000036 | 3 | 0 | 5590 |


| Language | Sites | Pages | 0.33 word | 0.32 word | Peer word | 0.33 four | 0.32 four | Peer four |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| en | 4074 | 4960 | 0.8052 | 0.8052 | 0.8255 | 0.7816 | 0.7816 | 0.7987 |
| non_en | 554 | 633 | 0.7292 | 0.7292 | 0.7761 | 0.7096 | 0.7096 | 0.7480 |


| Style | Sites | Pages | 0.33 word | 0.32 word | Peer word | 0.33 four | 0.32 four | Peer four |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Conversational | 462 | 507 | 0.7312 | 0.7312 | 0.7020 | 0.6874 | 0.6874 | 0.6615 |
| Normal | 4209 | 5086 | 0.8031 | 0.8031 | 0.8316 | 0.7820 | 0.7820 | 0.8061 |


| Level | Sites | Pages | 0.33 word | 0.32 word | Peer word | 0.33 four | 0.32 four | Peer four |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| hard | 1580 | 1768 | 0.7324 | 0.7323 | 0.7722 | 0.7058 | 0.7058 | 0.7386 |
| mid | 2079 | 2318 | 0.7985 | 0.7984 | 0.8265 | 0.7738 | 0.7738 | 0.7993 |
| simple | 1295 | 1507 | 0.8690 | 0.8690 | 0.8657 | 0.8522 | 0.8522 | 0.8472 |

## Interpret the gaps

Spider led on the conversational and simple subsets by page mean. It trailed on normal and difficult pages. Among the 633 pages labeled `non_en`, the word F1 gap was 0.0469. That group combines languages. These categories come from the source, can overlap across tables and have no separate uncertainty intervals.

This measures **text coverage on cleaned HTML snapshots**. The [protocol](PROTOCOL.md) uses the text of human-selected HTML regions as the reference. Both readers return Markdown. The scorer renders it, strips markup and tokenizes visible text. Link targets, table geometry, math, latency and browser behavior fall outside this comparison. The scores cannot be compared directly with the WebMainBench leaderboard or our [earlier Markdown reference](../webmain/PROSPECTIVE_RESULTS.md).

The screen excluded sites and overlap found across 6,075 earlier inputs. New sites can share templates or translations with earlier ones. Alternate host names and snippets inside longer pages can evade overlap detection. We removed explicit annotation marks and unwrapped annotation elements. Reserialization can change malformed HTML. Some source attributes and styling remain. We cannot establish that either reader has never encountered a page elsewhere.

## Check the run

We published the [plan](https://github.com/mstuart/blood-spider/commit/ccc77fa), reproduced the [manifest](https://github.com/mstuart/blood-spider/commit/130dfb7) byte for byte and [froze the releases and scorer](https://github.com/mstuart/blood-spider/commit/1522f23) before running any reader on the selection. The Linux run denied socket creation. Each Spider call launched a fresh CLI and each Trafilatura call used a fresh child after import. The nominal 30-second limits include child launch for Python. The CLI subprocess timeout starts after process creation.

Use the standard library to check the [recorded rows](results.json), recompute both paired intervals and compare the summaries.

```sh
python3 -I -B benchmarks/regions/experiment.py --verify benchmarks/regions/results.json
```

Follow the [replay instructions](EXPERIMENT.md) to reproduce predictions from the archived inputs and executable releases. Treat further runs on these pages as development results.
