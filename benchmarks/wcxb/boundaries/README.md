# Where does the story end?

Try the [Friday ferry example](../../../examples/README.md#separate-an-announcement-from-replies). The operator announces a 20:15 sailing from South Pier. A passenger asks for 21:00. The author's biography mentions East Pier. Which time and place would you put on a departure board?

* Use [`article`](../../../docs/articles.md#keep-the-byline-separate-from-the-biography) for the announcement and byline. The experimental reader can leave out a separate author profile after the story.
* Use [`markdown --focus`](../../../docs/pages/api.md#choose-a-markdown-reader) for formatted content. It can omit a marked list of replies after a story in the same main region. It still includes the biography in this example.
* Use plain `markdown` or select `.comments li` when the discussion matters.

## What changed since 0.70?

On 775 articles, **six improved on both measures and 769 stayed the same**. Five development articles lost 384 extra words in total without losing a matched word. On one previously scored article, removing 14 extra words also removed two matched words. It lost 16 extra four-token sequences and kept every matched sequence. The retry showed the same changes. No empty or error count changed.

On one mixed development page, focused Markdown shrank from 3,956 words to 232. It kept all 120 previously matched words and 117 matched four-token sequences. The other 354 WCXB pages matched 0.70.

Both builds report `spider 0.70.0`. The [candidate source](https://github.com/mstuart/blood-spider/commit/95d4ac4097a3f500455ccee4258c5dcd3c54b02a) predates the change to sibling loading boxes. The baseline SHA-256 starts with `7c93d5d1` and the candidate with `b88acec9`. The [verification script](check.py) pins both full digests. [Compare the earlier build](../../regions/READERS70.md) before attributing a change to the new readers.

We used authorized local copies of Murrough Foley’s [Web Content Extraction Benchmark](../) (WCXB, CC BY 4.0) and OpenDataLab’s [WebMainBench](../../webmain/) (Apache 2.0). We used the 330 articles, 253 mixed pages and WebMainBench during development. We kept the other WCXB groups separate for this change. All groups have prior results. **These comparisons measure progress on known pages.** A new evaluation on unseen sites is still needed.

## How often did Spider agree with the reference?

Word F1 balances missing words against extra words. Four-token F1 counts sequences of four consecutive tokens, so it also rewards keeping phrases together. Scores include every page. An error or an empty result earns zero. The tables show Spider first in each pair. The peer is Trafilatura 2.4.0.

### Articles

[Article results](articles.json) give each page equal weight. The optional [stream retry](../guides65/STREAMS.md) can join fragments when `article` returns an empty body.

| WCXB articles | Word F1 | Four-token F1 | Empty | Errors | Word wins / losses / ties |
| --- | --- | --- | --- | --- | --- |
| 330 development | 0.9515 / 0.9413 | 0.9416 / 0.9291 | 4 / 0 | 0 / 0 | 143 / 133 / 54 |
| 330 with retry | 0.9545 / 0.9413 | 0.9447 / 0.9291 | 3 / 0 | 0 / 0 | 143 / 132 / 55 |
| 295 comparison | 0.9605 / 0.9442 | 0.9460 / 0.9277 | 0 / 0 | 0 / 0 | 144 / 96 / 55 |
| 150 replay | 0.9553 / 0.9681 | 0.9466 / 0.9575 | 1 / 0 | 0 / 0 | 66 / 55 / 29 |
| All 775 | 0.9556 / 0.9476 | 0.9443 / 0.9340 | 5 / 0 | 0 / 0 | 353 / 284 / 138 |
| All 775 with retry | 0.9569 / 0.9476 | 0.9456 / 0.9340 | 4 / 0 | 0 / 0 | 353 / 283 / 139 |

**Trafilatura led on the 150-page replay** and returned text on every article. The retry recovered one of Spider’s five empty results from the saved HTML. It left both comparison groups unchanged.

Across 775 articles, the paired 95% interval for Spider minus Trafilatura barely cleared zero on word F1 (+0.00006 to +0.01556). The four-token interval ran from +0.00192 to +0.01821. With retry the intervals were +0.00190 to +0.01649 and +0.00365 to +0.01900. These estimates resample sites 10,000 times. They cannot account for development on known pages or the choice to pool three existing groups.

### Mixed pages

[Focused Markdown results](mixed.json) give each site equal weight. On the 253 development pages, word F1 rose from 0.7935 and four-token F1 rose from 0.7466. The [102-page comparison](../transfer/) reproduced every previous output.

| Pages | Word F1 | Four-token F1 | Empty | Errors | Word wins / losses / ties |
| --- | --- | --- | --- | --- | --- |
| WCXB · 253 pages, 240 sites | 0.7961 / 0.7833 | 0.7492 / 0.7280 | 1 / 0 | 0 / 0 | 119 / 131 / 3 |
| WCXB · 102 pages, 92 sites | 0.8460 / 0.8133 | 0.8026 / 0.7764 | 0 / 0 | 0 / 0 | 46 / 56 / 0 |
| WebMainBench · 5,593 pages, 4,611 sites | 0.8466 / 0.8180 | 0.8236 / 0.7907 | 0 / 1 | 0 / 0 | 2,858 / 2,511 / 224 |

Trafilatura won more pages in **both WCXB groups**. Larger gains on fewer pages can raise the average. The paired 95% site intervals for the word F1 difference include zero in both groups (−0.0116 to +0.0382 and −0.0032 to +0.0735). Giving each page equal weight instead puts Spider at 0.7963 versus 0.7877 on 253 pages and 0.8481 versus 0.8181 on 102 pages.

For [WebMainBench](regions.json), we reran Spider on all 5,593 pages. Every status, count and output digest matched the [earlier replay](../../regions/focus69.json). The full comparison reuses [verified Trafilatura results](../../regions/READERS69.md#what-changed-on-mixed-pages). We ran both readers again on the [same 128-page sample](efficiency.json) for timing.

### How uncertain are the four-token scores?

The original mixed-page protocol reports a paired interval for words. We added the same calculation for four-token sequences on the [0.70 baseline](../mixed_sites/focus70.json). This table covers the earlier build. The experimental reader changed one of the 253 pages.

| WCXB baseline | Spider minus Trafilatura, four-token F1 | Paired 95% interval | Page wins / losses / ties |
| --- | ---: | --- | --- |
| 253 pages | +0.01859 | −0.00835 to +0.04589 | 125 / 125 / 3 |
| 102 pages | +0.02625 | −0.01041 to +0.06722 | 46 / 56 / 0 |

Both intervals include zero. On the 102 pages, the experimental reader reproduced every 0.70 answer, so the same interval applies there. The average advantage alone does not establish a lead on new sites.

To check this table, run the following commands offline from the repository root with Python 3.12.

```sh
python3 -IBS benchmarks/wcxb/mixed_sites/intervals70.py
python3 -IBS benchmarks/wcxb/mixed_sites/test_focus69.py
```

The [script](../mixed_sites/intervals70.py) checks the saved observations and reproduces the original word intervals before reporting the four-token comparison. It gives each site one vote, keeps pages from the same site together and draws 10,000 samples with replacement. Page wins use one vote per page.

## What did extraction cost?

We pinned each comparison to one Linux CPU and ran the workloads in sequence. The WCXB article and mixed comparisons changed reader order over six timed rounds after warmup. Rates use median elapsed time on the same saved pages. They exclude startup, downloads, browser work and scoring. Proportional set size (PSS) counts private memory and a share of shared memory. We measured the memory each worker retained after a pass. The WebMainBench sample used four timed rounds. Peak memory may be higher.

| Workload | Spider pages/s | Trafilatura pages/s | Spider PSS | Trafilatura PSS |
| --- | ---: | ---: | ---: | ---: |
| 775 articles | 649.8 | 37.7 | 15.3 MiB | 52.8 MiB |
| Same 775 with retry | 600.4 | 37.7 | 15.6 MiB | 52.8 MiB |
| 253 mixed pages | 451.1 | 19.2 | 30.4 MiB | 86.0 MiB |
| 102 mixed pages | 707.3 | 27.8 | 9.6 MiB | 38.4 MiB |
| 128 WebMainBench pages | 982.7 | 38.2 | 10.2 MiB | 39.9 MiB |

Against 0.70, the candidate finished faster in four of six rounds on 253 pages (433.1 to 451.1 pages/s), but only two of six on 102 (739.5 to 707.3 pages/s). Median retained PSS rose by 240 KiB and 352 KiB respectively. A single run does not establish a consistent speed change.

## Did the reader choice matter?

On the [150-page replay](replay.json), `article` beat both `prose` (0.9478 word F1 and 0.9376 four-token F1, one empty) and `markdown --focus` (0.9211 and 0.9092, no empties). All three readers had zero errors. Trafilatura still led on both measures.

[Go Readability 2.1.3](go.json) returned text on every page. It scored 0.95436 word F1 and 0.94654 four-token F1 versus Spider’s 0.95528 and 0.94655. Neither had an error. The paired 95% word interval (−0.0207 to +0.0196) leaves the order uncertain. For this comparison [the checker](check.py) averages each page’s four-token F1. The Go report also includes a separate aggregate score.

Both native workers returned plain text. Spider finished faster in all four pairs (769.7 versus 90.3 pages/s) and retained less memory (8.7 versus 12.9 MiB). These numbers cover the 150 articles only. In the [earlier 388-page prose comparison](../../regions/READERS70.md#where-did-go-readability-lead), Go retained less memory than Spider with the default allocator.

## Verify the saved numbers

From the repository root with Python 3.12, run the following offline. The checks check the recorded counts and output digests, recalculate the scores and compare the two runs of the same 150 pages. They validate recorded timing samples. New timings require running the workers.

```sh
sh benchmarks/wcxb/boundaries/verify.sh
```

## Run the readers again

Prepare the [WCXB checkout and Python environment](../../regions/READERS70.md#rerun-the-readers-on-your-machine), [WebMainBench inputs](../../regions/README.md) and [Go Readability worker](../../reader_throughput/peer_go/). Use CPython 3.12.14 on Linux. Set `py` to the virtual environment's Python, `WCXB` to the local checkout, `FULL` to the compressed WebMainBench JSONL, `GO_PEER` to the Go worker and `CPU` to one available logical CPU. Set `out` to an empty directory.

Use the recorded [0.70 build](../../regions/READERS70.md) as `BEFORE` and the experimental build as `AFTER`. The comparison requires the exact baseline build. For a local candidate, supply its own digest. Disconnect from the network before measuring.

```sh
set -eu
g=benchmarks/wcxb/guides65
m=benchmarks/wcxb/mixed_sites
c=benchmarks/wcxb/readers64
r=benchmarks/regions
sha=$(sha256sum "$AFTER" | cut -d' ' -f1)
measure() { taskset -c "$CPU" "$py" -B "$@"; }

measure "$g/article_next.py" --sha256 "$sha" --wcxb "$WCXB" \
  --spider "$AFTER" --measure "$out/articles.json"
measure "$m/next.py" --version 0.70.0 --after-sha256 "$sha" --wcxb "$WCXB" \
  --before "$BEFORE" --after "$AFTER" --measure "$out/mixed.json"
measure "$c/compare.py" --wcxb "$WCXB" --spider "$AFTER" --measure "$out/replay.json"
measure "$g/go_peer.py" --wcxb "$WCXB" --reference "$out/replay.json" \
  --spider "$AFTER" --go "$GO_PEER" --measure "$out/go.json"
measure "$r/development.py" --focus --full "$FULL" --spider "$AFTER" --run "$out/regions.json"
measure "$r/efficiency.py" --focus --full "$FULL" --spider "$AFTER" \
  --reference "$r/focus69.json" --measure "$out/efficiency.json"
```
