# Compare Spider 0.70 with Trafilatura and Go Readability

To read a story, start with [`article`](../../docs/articles.md). If you need the addresses behind the words, [extract the links](../../examples/README.md#check-a-list-against-the-story). On a page with tables, lists and paragraphs, try [`markdown --focus`](../../docs/pages/api.md#choose-a-markdown-reader).

**Spider led on average across all 775 articles. Trafilatura led on the 150-article group.** Spider also led on both average scores across the mixed groups below. It lost more individual pages than it won on both WCXB mixed groups. All of these pages have been measured before.

We used local copies of Murrough Foley’s [Web Content Extraction Benchmark (WCXB)](../wcxb/) under CC BY 4.0 and OpenDataLab’s [WebMainBench](../webmain/) under Apache 2.0. We used the 330 articles, 253 mixed pages and WebMainBench results during development. We kept the other WCXB groups separate during these changes. None supplies a new independent test. The data files here contain counts and digests.

## When did the story change?

Some authors introduce a list of links and then explain what the list means. Spider can keep those labels when it finds the surrounding paragraphs in the same story. It can also leave out newsletter or SMS signup panels with a contact field and submit control in the same form when the story stands on its own.

On the [330 development articles](../wcxb/guides65/article70.json), four bodies changed from 0.69. All four improved on both measures. The reader recovered 487 reference words. It removed 200 extra words from one article but added 16 on another. On the 295-article group, one output changed and improved on both measures. On the 150-article group, two outputs changed and both got worse. Across those 150 pages, mean word F1 fell by 0.000019 and four-token F1 fell by 0.000039.

Across all 775 pages, five articles improved, two lost ground and 768 matched. Neither mode changed its empty or error count. The [0.69 comparison](READERS69.md) shows the previous scores.

Word F1 balances extra words against missing words. Four-token F1 checks whether consecutive words stay together. Each article gets one vote on both metrics. An empty answer or an error scores zero. The retry runs `article --resolve-streams` on the saved files. It can join fragments when the ordinary reader returns an empty body.

| WCXB articles | Spider word | Trafilatura word | Spider four-token | Trafilatura four-token | Empty, Spider / peer | Errors, Spider / peer |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 330 development articles | 0.9506 | 0.9413 | 0.9408 | 0.9291 | 4 / 0 | 0 / 0 |
| Same 330 with retry | 0.9536 | 0.9413 | 0.9438 | 0.9291 | 3 / 0 | 0 / 0 |
| 295 other articles | 0.9605 | 0.9442 | 0.9460 | 0.9277 | 0 / 0 | 0 / 0 |
| 150 previously scored articles | 0.9553 | 0.9681 | 0.9465 | 0.9575 | 1 / 0 | 0 / 0 |
| All 775 | 0.9553 | 0.9476 | 0.9439 | 0.9340 | 5 / 0 | 0 / 0 |
| All 775 with retry | 0.9566 | 0.9476 | 0.9452 | 0.9340 | 4 / 0 | 0 / 0 |

### How consistent was the lead?

These 95% intervals use 10,000 paired bootstrap draws by site. Each sampled site contributes all of its pages. An interval that crosses zero leaves the direction uncertain. Resampling cannot correct for prior tuning or the decision to combine three known groups.

| Spider minus Trafilatura | Word F1 | Four-token F1 | Word wins / losses / ties |
| --- | ---: | ---: | ---: |
| All 775 | −0.0003 to +0.0151 | +0.0015 to +0.0178 | 350 / 285 / 140 |
| All 775 with retry | +0.0016 to +0.0160 | +0.0033 to +0.0186 | 350 / 284 / 141 |
| 295 other articles | +0.0071 to +0.0266 | +0.0080 to +0.0301 | 144 / 96 / 55 |
| 150 previously scored articles | −0.0366 to +0.0050 | −0.0351 to +0.0074 | 66 / 55 / 29 |

## How did the readers handle mixed pages?

On [253 WCXB development pages and 102 pages from 92 other sites](../wcxb/mixed_sites/focus70.json), the status and output digest for every focused answer matched 0.69. The [102-page study](../wcxb/transfer/) first ran with a separate set of sites in 0.67.

| Mixed pages | Spider word | Trafilatura word | Spider four-token | Trafilatura four-token | Empty, Spider / peer | Errors, Spider / peer |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 253 WCXB · focus | 0.7935 | 0.7833 | 0.7466 | 0.7280 | 1 / 0 | 0 / 0 |
| 102 WCXB · focus | 0.8460 | 0.8133 | 0.8026 | 0.7764 | 0 / 0 | 0 / 0 |
| [388 WebMainBench pages](../reader_throughput/all70.json) · prose | 0.8749 | 0.8623 | 0.8547 | 0.8426 | 0 / 0 | 0 / 0 |
| [5,593 WebMainBench pages](focus70-replay.json) · focus | 0.8466 | 0.8180 | 0.8236 | 0.7907 | 0 / 1 | 0 / 0 |

The focus rows weight sites equally. The prose row weights pages equally. The WebMainBench groups can overlap. Keep them separate.

* On 253 pages Spider won 119, lost 131 and tied 3 on word F1. On 102 pages it won 46 and lost 56. The 95% intervals for the site difference include zero for both groups, from −0.0159 to +0.0363 and from −0.0032 to +0.0735.
* On 388 pages Spider won 139, lost 195 and tied 54. On 5,593 pages it won 2,858, lost 2,511 and tied 224. We reran Spider on all 5,593 and checked the counts, statuses and output digests against [0.69](focus69.json). The full Trafilatura comparison uses its [verified 0.69 replay](READERS69.md#what-changed-on-mixed-pages). We timed both readers again on the same 128-page sample.

## How fast were the readers?

| Workload | Spider pages/s | Trafilatura pages/s | Spider PSS | Trafilatura PSS |
| --- | ---: | ---: | ---: | ---: |
| 775 articles | 574.5 | 33.8 | 13.5 MiB | 50.0 MiB |
| Same 775 with retry | 634.9 | 33.8 | 14.2 MiB | 50.0 MiB |
| 253 mixed pages · focus | 384.4 | 15.8 | 26.8 MiB | 82.9 MiB |
| 102 other mixed pages · focus | 617.9 | 27.6 | 5.7 MiB | 35.8 MiB |
| 388 mixed pages · prose | 459.3 | 23.4 | 51.5 MiB | 90.6 MiB |
| 128 of 5,593 mixed pages · focus | 930.2 | 38.4 | 7.9 MiB | 39.1 MiB |

Each comparison pinned the workers to one Linux CPU. We measured warmed readers on saved pages. The rates exclude downloads, browser work, scoring and startup. Several comparisons ran concurrently on separate CPUs on the same host. We switched the order of the three WCXB readers across six timed rounds. The retry finished faster than the ordinary reader in three rounds and slower in three. The medians above do not establish a speedup from enabling the retry.

PSS is proportional set size. It counts private memory and a share of shared pages. The 388-page [Python timing](../reader_throughput/all70.json) and [memory comparison](../reader_throughput/retained70.json) include the client and use separate runs. The other rows report the workers alone. For the 128-page sample, see the [four timed rounds](efficiency70.json).

### Did the changes cost time or memory?

On the first WCXB run, 0.70 was slower than 0.69 in four of six rounds on each mixed group. It retained about 3.5 MiB less on 253 pages and 4.0 MiB less on 102. We [repeated both groups without other benchmarks running](../wcxb/mixed_sites/focus70-repeat.json). All three readers reproduced every output and status.

| Second run | 0.69 pages/s | 0.70 pages/s | Trafilatura pages/s | 0.70 faster than 0.69 | PSS in MiB, 0.69 / 0.70 / peer |
| --- | ---: | ---: | ---: | ---: | ---: |
| 253 mixed pages | 481.8 | 482.5 | 21.0 | 2 of 6 rounds | 30.5 / 31.3 / 86.0 |
| 102 other mixed pages | 797.0 | 823.6 | 35.6 | 4 of 6 rounds | 9.7 / 9.9 / 37.9 |

On 253 pages, 0.70 had a slightly higher median rate even though 0.69 won more paired rounds. The medians need not come from the same round. On both groups the memory difference reversed. We saw no consistent gain over 0.69 for focused Markdown.

On [eight pairs of fresh prose workers](../reader_throughput/FRAMES70.md), Spider 0.70 finished faster than 0.69 in seven and slower in one. Median worker CPU fell from 505 to 415 ms across 388 pages. Median retained PSS after the full pass fell from 27,914 to 27,170 KiB. All statuses and Markdown digests matched. These worker-only memory numbers exclude Python.

## Where did Go Readability lead?

On [150 articles](../wcxb/guides65/go70.json), Spider averaged 0.9553 word F1 and Go Readability 2.1.3 averaged 0.9544. Go returned text for all 150. Spider missed one. Both workers returned plain text.

On the [388-page native comparison](../reader_throughput/peer_go/results70.json), Go retained less memory than Spider at default settings. Spider returned Markdown and Go returned plain text. We checked each answer against its own prior output. [Go’s earlier scores](../reader_throughput/go62.json) were 0.8680 word F1 and 0.8513 four-token F1.

| Native workers | Spider pages/s | Go pages/s | Spider PSS | Go PSS |
| --- | ---: | ---: | ---: | ---: |
| 150 articles | 681.2 | 81.2 | 6.6 MiB | 12.9 MiB |
| 388 pages · prose | 748.6 | 64.5 | 25.0 MiB | 21.9 MiB |
| Same 388 · allocator trial | 726.1 | 73.3 | 8.3 MiB | 21.2 MiB |

The [allocator trial](../reader_throughput/peer_go/trim70.json) applied [optional glibc settings](../../docs/query.md#reduce-worker-memory-on-linux) to Spider. Its retained memory fell to 8.3 MiB. Its median rate also fell. These two runs took place at different times. They cannot isolate the effect of the allocator.

## What changed on earlier tests?

On the [Dragnet articles](../unseen/), one of 200 development pages changed. Spider recovered 16 more four-token sequences and returned three fewer extra sequences. Four-token F1 rose from 0.95196 to 0.95200. All 292 previously held-out answers matched, with F1 of 0.93565. Neither group had errors or empty pages. Dragnet combines page-average precision and recall, so compare its scores within that study.

The [0.70 review](../reader70.json) records the Dragnet change and the one change on 295 WCXB articles. The [480-page replay](../figures/results70.json) covers the other 330 and 150 articles. Those three WCXB groups make up the same 775 articles above.

## Verify these results

Start at the repository root with Python 3.12. The checks use only the standard library and saved observations. They recompute scores, paired comparisons and reader identities. They cannot reproduce timings without the original machines and inputs.

```sh
set -eu
a=benchmarks/reader_throughput
r=benchmarks/regions
c=benchmarks/wcxb/readers64
g=benchmarks/wcxb/guides65
sites=benchmarks/wcxb/mixed_sites
sha=7c93d5d1265981f6bae3432dda66d6689438f5e1a714ede3c1a781cfb41e66e9
python3 -IBS benchmarks/reader70.py dragnet
python3 -IBS benchmarks/reader70.py wcxb
python3 -IBS benchmarks/figures/run.py --verify
python3 -IBS "$g/test_article_next.py"
python3 -IBS "$g/article_next.py" --verify "$g/article70.json" --sha256 "$sha"
python3 -IBS "$sites/focus70.py" --verify "$sites/focus70.json" --after-sha256 "$sha"
python3 -IBS "$sites/focus70.py" --verify "$sites/focus70-repeat.json" --after-sha256 "$sha"
python3 -IBS "$c/compare.py" --verify "$c/results70.json"
python3 -IBS "$g/go_peer.py" --reference "$c/results70.json" --verify "$g/go70.json"
python3 -IBS "$a/protocol.py" --all-known --prose --verify "$a/all70.json"
python3 -IBS "$a/footprint.py" --report "$a/all70.json" --verify "$a/retained70.json"
python3 -IBS "$a/peer_go/compare.py" --reference "$a/all70.json" --verify "$a/peer_go/results70.json"
python3 -IBS "$a/peer_go/compare.py" --trim --reference "$a/all70.json" --verify "$a/peer_go/trim70.json"
python3 -IBS "$r/efficiency.py" --focus --reference "$r/focus69.json" --verify "$r/efficiency70.json"
python3 -IBS "$a/test_frames.py"
for name in transfer markers prune combined; do
  python3 -IBS "$a/frames.py" --reference "$a/all69.json" --verify "$a/frame-$name.json"
done
python3 -IBS benchmarks/reader_throughput/check70.py "$sha"
```

The [388-page trials](../reader_throughput/FRAMES70.md) include the experimental source patches and the method for repeating each worker comparison.

## Rerun the readers on your machine

Follow the [WCXB setup](../wcxb/guides65/STREAMS.md) to prepare the licensed input. Set `WCXB` to your local WCXB repository. Set `work` to a writable directory outside the checkout. On Linux, use CPython 3.12.14 with the [mixed-page dependencies](../wcxb/mixed_sites/README.md#reproduce-the-selection). The Markdown reader needs two packages in addition to the article dependencies.

```sh
python3.12 -m venv "$work/reader-env"
py="$work/reader-env/bin/python"
"$py" -m pip install -r benchmarks/articles/requirements.txt markdown-it-py==4.0.0 mdurl==0.1.2
```

Disconnect from the network. Set `BEFORE` and `AFTER` to the 0.69 and 0.70 executables. Use the recorded 0.69 build. For your own 0.70 build, supply its actual SHA-256 digest. Use one available Linux CPU and new report paths.

```sh
g=benchmarks/wcxb/guides65
m=benchmarks/wcxb/mixed_sites
sha=$(sha256sum "$AFTER" | cut -d' ' -f1)
taskset -c "$CPU" "$py" -B "$g/article_next.py" --sha256 "$sha" --wcxb "$WCXB" --spider "$AFTER" --measure new-articles.json
taskset -c "$CPU" "$py" -B "$m/focus70.py" --after-sha256 "$sha" --wcxb "$WCXB" --before "$BEFORE" --after "$AFTER" --measure new-mixed.json
```

To check every focused answer, follow the [WebMainBench region setup](README.md). Set `FULL` to the local compressed JSONL file. The replay fails if any status, count or digest changes.

```sh
r=benchmarks/regions
"$py" -B "$r/development.py" --focus --full "$FULL" --spider "$AFTER" --replay "$r/focus69.json"
```
