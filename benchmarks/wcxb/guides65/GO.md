# Compare Spider and Go Readability on saved articles

Spider 0.65 finished first in all four paired runs on **150 labeled WCXB articles from 143 domains**. Go Readability took 9.18 times as long in the median pair. Both readers produced plain text. The difference in mean word F1 was too small to establish an accuracy advantage.

| Reader | Mean word F1 | Four-token F1 | Exact pages | Empty pages | Errors | Pages/s | Retained PSS (KiB) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Spider 0.65.0 | 0.95528 | 0.95568 | 34 | 1 | 0 | 570.8 | 6,699.5 |
| Readeck Go Readability 2.1.3 | 0.95436 | 0.95289 | 27 | 0 | 0 | 62.4 | 13,270 |

Spider returned text on 149 articles and abstained once. Go returned text on all 150. The mean word F1 difference for Spider minus Go was +0.00092. The paired 95% interval ranged from −0.02067 to +0.01958. We resampled whole domains with replacement 10,000 times using seed 1400.

## What the scores cover

We reused the [original WCXB selection and references](../PROTOCOL.md) unchanged. These historical pages cannot show how often either reader accepts non-articles or how well it performs on new sites. The references use model-assisted labeling and human review. Additional review of difficult cases for familiar extractors may affect comparisons.

WCXB © 2026 [Murrough Foley](https://github.com/Murrough-Foley/web-content-extraction-benchmark/tree/c039d5ee9f5a3a984a0e167e63aacd04e76e78a9), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The [report](go.json) contains derived counts, hashes, and measurements.

We scored only the article body. Spider's `batch article` replies also contain metadata. The controller reads `article.text` and adds the final newline that `article FILE --text` prints on success. Every status, score row, and text hash matched the [Spider 0.65 reference](../readers64/results65.json). The [Go worker](../../reader_throughput/peer_go/worker.go) uses the default parser with no page URL and returns `Article.RenderText` unchanged.

Word F1 counts repeated lowercase words and averages the page scores, including zero for an empty prediction or error. Four-token F1 combines mean precision and recall for case-sensitive sequences. Its precision average excludes empty predictions. An exact match requires identical case-sensitive token sequences.

## How we measured the workers

Each pair used the same shuffled page order for both readers. The starting reader alternated across four pairs. One worker ran at a time on Linux CPU 2 with `GOMAXPROCS=1`. Each fresh worker read all 150 pages once to warm up, then repeated the pass. All text and statuses had to match across passes. A worker failure, malformed reply, or timeout stops the run.

The controller sent identical pre-encoded UTF-8 JSON strings, one HTML page at a time. Timing covered each write through receipt of the full JSON reply, including Spider's metadata. It excluded startup, controller decoding, hashing, and scoring. Each rate divides 150 by that reader's median pass duration. The time ratio uses the median of the four within-pair ratios.

Retained proportional set size (PSS) is the median of four worker readings from `/proc/PID/smaps_rollup` after the timed passes. Linux divides shared memory among the processes that map it. These snapshots exclude the controller and can miss memory peaks. Host load and garbage collection can affect the readings.

## Verify or repeat

Run these checks from the repository root with Python 3.12. Verification uses only the standard library and needs no WCXB checkout. It checks the reference, ordered output hashes, and summaries. It cannot independently confirm the host measurements.

```sh
dir=benchmarks/wcxb/guides65
python3 -IBS "$dir/test_go_peer.py"
python3 -IBS "$dir/go_peer.py" --verify "$dir/go.json"
```

For a new run, use Linux amd64, CPython 3.12.14, and the [pinned WCXB checkout](../README.md#replay-a-release-binary) at `$work/wcxb`. Build the [pinned Go worker](../../reader_throughput/peer_go/README.md#run-the-comparison) with Go 1.27.5 into `$work/worker`. Set `CPU` to one available logical CPU. Keep the run offline.

The default reference requires the recorded Spider executable. For a local Spider 0.65.0 build, first [generate a matching reference](../readers64/README.md#verify-or-rerun) with `readers64/compare.py` and the same executable. Set `ref` to that new report in both commands below.

```sh
ref=benchmarks/wcxb/readers64/results65.json
taskset -c "$CPU" python3.12 -IBS "$dir/go_peer.py" --measure "$work/go.json" \
  --reference "$ref" --spider ./spider --go "$work/worker" --wcxb "$work/wcxb"
python3.12 -IBS "$dir/go_peer.py" --verify "$work/go.json" --reference "$ref"
```
