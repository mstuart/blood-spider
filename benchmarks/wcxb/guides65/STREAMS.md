# Retry empty articles from a saved stream

**Earlier experiment.** For the current reader, see the [0.69 comparison](../../regions/READERS69.md). To reproduce the experiment, use [the original research build](https://github.com/mstuart/blood-spider/tree/f2e3c180d5d8e9f7d2bca8f2e817db8ef2989ab4). The binary reports `spider 0.68.0` and has a different digest from the [0.68 candidate](../../regions/READERS68.md). Check the [research binary digest](streams.json) before comparing results.

The experimental flag recovered **one of five missing articles**. It kept every previously successful article unchanged. That one page came from the 330-page development group. We inspected it to understand why the reader returned an empty body. These results measure known pages, with no independent article test.

## What changed?

Some publishers send the headline and paragraphs in separate parts of the HTML. A reader that skips every hidden element can miss the story. A reader that keeps all hidden elements can mix drafts and unrelated material into the answer.

Spider first runs the ordinary reader. If the body is empty, it can check a small set of literal React placement instructions without executing JavaScript. The retry requires an unambiguous sequence of templates and fragments. Each selected passage must come from the same confirmed placement chain. It also requires a matching title and substantial prose. A filtered Blood document cannot restore a hidden segment through the detached reader.

Our first prototype still missed the story. An early opt-in build then recovered it but lost an existing result on another page. The comparison stopped at the first mismatch. We moved the retry after the ordinary reader and repeated the whole comparison. The [completed run](streams.json) reproduced all 775 previous default statuses and text digests. With the flag, the recovered story matched all 794 reference words and 791 four-token sequences without extra text. The other 774 pages kept their results.

## Which reader scored higher?

The [fresh comparison](stream-peer.json) ran both Spider and Trafilatura 2.4.0 on all 775 pages. It checked each reply against the corresponding saved status and text digest, including warmup. The word and four-token columns below average each page’s F1, counting empty answers and errors as zero. This differs from [combining mean precision and recall](../../regions/READERS68.md#how-does-the-scoring-handle-an-empty-article) for the original article four-token score.

| WCXB articles | Spider word | Trafilatura word | Spider four-token | Trafilatura four-token | Empty, Spider / Trafilatura |
| --- | ---: | ---: | ---: | ---: | ---: |
| 330 development | 0.9479 | 0.9413 | 0.9380 | 0.9291 | 3 / 0 |
| 295 other known | 0.9605 | 0.9442 | 0.9460 | 0.9277 | 0 / 0 |
| 150 replay | 0.9553 | 0.9681 | 0.9466 | 0.9575 | 1 / 0 |
| **All 775** | **0.9541** | **0.9476** | **0.9427** | **0.9340** | **4 / 0** |

Neither reader reported an extraction error. Trafilatura returned text on all 775 articles and led on the 150-page group. By word F1, Spider won 348 pages, tied on 141, and lost 286. By four-token F1, it won 347, tied on 139, and lost 289.

We [resampled the 754 sites](stream-intervals.json) 10,000 times with replacement using seed 6800. Each sampled site contributes all its articles to both means. The middle 95% of paired differences for Spider minus Trafilatura spans −0.0005 to +0.0134 for word F1 and +0.0012 to +0.0160 for four-token F1. The word interval includes zero. Neither interval accounts for development on these pages.

## What did the retry cost?

Each run pinned both workers to the same Linux CPU. We warmed each on the full set, timed four pairs, changed page order, and alternated the starting worker. Rates use the median elapsed time for a pass. Retained proportional set size (PSS) measures memory after a pass and can miss peaks. Timings exclude downloads, startup, and scoring.

| Pair | Worker | Pages/s | Retained MiB |
| --- | --- | ---: | ---: |
| [Two modes](streams.json) | Default article | 591.5 | 16.0 |
| Two modes | Resolve streams | 694.2 | 16.4 |
| [Two readers](stream-peer.json) | Resolve streams | 650.3 | 19.1 |
| Two readers | Trafilatura | 38.4 | 48.7 |

The optional path retained about 0.4 MiB more than the default in the first run. It also finished first in all four pairs. Only five pages needed a retry. The shared host and small sample give us little evidence of a general speedup. In the second run, the median paired elapsed time for Trafilatura was 18.1 times Spider’s. Compare within each pair.

## Did the mixed-page output change?

No. The [replay on 5,593 WebMainBench pages](../../regions/focus-streams.json) reproduced every status and output hash from the [0.68 candidate](../../regions/focus68.json). Across 4,611 sites, focused Markdown retained 0.8466 word and 0.8236 four-token F1 against Trafilatura’s archived 0.8180 and 0.7907. Spider returned no empty replies. Trafilatura returned one. Neither reported an error.

We [timed both readers again on the same 128-page sample](../../regions/efficiency-streams.json). Spider processed 997.9 pages/s with 9.8 MiB retained, and Trafilatura processed 34.8 pages/s with 40.0 MiB retained. Neither reader returned an empty reply in this sample. This is a separate workload from the article comparison.

## Verify without a corpus

Use Python 3.12 from the repository root. Verification checks archived hashes and recomputes the reports.

```sh
g=benchmarks/wcxb/guides65
r=benchmarks/regions
python3 -IBS "$g/test_streams.py"
python3 -IBS "$g/test_stream_peer.py"
python3 -IBS "$g/test_stream_intervals.py"
python3 -IBS "$g/streams.py" --verify "$g/streams.json"
python3 -IBS "$g/stream_peer.py" --reference "$g/streams.json" --verify "$g/stream-peer.json"
python3 -IBS "$g/stream_intervals.py" --reference "$g/streams.json" --peer "$g/stream-peer.json" | diff - "$g/stream-intervals.json"
python3 -IBS "$r/development.py" --focus --verify "$r/focus-streams.json"
python3 -IBS "$r/compare_development.py" "$r/focus68.json" "$r/focus-streams.json"
python3 -IBS "$r/efficiency.py" --focus --reference "$r/focus-streams.json" --verify "$r/efficiency-streams.json"
```

## Repeat on licensed inputs

Use the [pinned WCXB checkout](README.md) at `$work/wcxb` and the [article dependencies](../../articles/requirements.txt) in a CPython 3.12.14 environment at `$py`. Choose an available logical CPU. Disconnect the network and use new report paths. Keep all 775 pages, including replies without text.

```sh
g=benchmarks/wcxb/guides65
taskset -c "$CPU" python3 -IBS "$g/streams.py" --measure "$work/streams.json" \
  --spider ./spider --wcxb "$work/wcxb"
taskset -c "$CPU" "$py" -IB "$g/stream_peer.py" --reference "$work/streams.json" \
  --measure "$work/stream-peer.json" --spider ./spider --wcxb "$work/wcxb"
python3 -IBS "$g/stream_intervals.py" --reference "$work/streams.json" \
  --peer "$work/stream-peer.json"
```

For the region replay, follow the [WebMainBench instructions](../../regions/READERS.md#run-the-comparison-again) with this branch’s executable. Keep the same CPU pin for each worker pair.

WCXB © 2026 Murrough Foley, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The reports contain derived counts and digests. Keep third-party page content and labels outside Git.
