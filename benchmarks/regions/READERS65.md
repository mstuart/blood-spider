# Which reader should I use in Spider 0.65?

Use [`article`](../../docs/articles.md) for a story and its metadata. For a document that mixes instructions, links, and tables, start with [`markdown --focus`](../../examples/README.md#compare-readers-on-the-same-page). For a story in Markdown, use [`prose --markdown`](../../docs/query.md#read-the-body-of-a-story).

**Spider scored higher on both mixed-page samples. Article results varied.** Trafilatura 2.4.0 led on both measures in the 150-article replay. Spider led on both in the 295-article group. The 330 development articles split the lead.

## Accuracy by workload

Higher is better. Word F1 penalizes both extra and missing words. Four-token F1 also tests whether the reader preserved groups of neighboring words. Compare readers across a row. The samples use different reference formats and weighting.

| Saved pages and Spider mode | Spider word F1 | Trafilatura word F1 | Spider four-token F1 | Trafilatura four-token F1 |
| --- | ---: | ---: | ---: | ---: |
| [330 articles used for development](../wcxb/guides65/) · article | 0.9364 | 0.9413 | 0.9405 | 0.9379 |
| [295 other known articles](../wcxb/guides65/peer.json) · article | 0.9605 | 0.9442 | 0.9498 | 0.9350 |
| [150 previously scored articles](../wcxb/readers64/results65.json) · article | 0.9553 | 0.9681 | 0.9557 | 0.9609 |
| [388 mixed pages](../reader_throughput/all65.json) · prose Markdown | 0.8749 | 0.8623 | 0.8547 | 0.8426 |
| [5,593 mixed pages](focus65.json) · focus Markdown | 0.8465 | 0.8180 | 0.8235 | 0.7907 |

**All five groups have been studied before.** None is a fresh independent evaluation. WCXB labels articles. WebMainBench’s 388 pages have Markdown references and no article labels. The larger sample has labeled regions. Spider used the same mode on every page in each group.

- **Articles.** Spider returned six empty bodies on the 330 and one on the 150. Trafilatura returned text for every article. The paired 95% intervals for the mean word F1 difference, Spider minus Trafilatura, were −0.0205 to +0.0088 on 330, +0.0072 to +0.0269 on 295, and −0.0364 to +0.0053 on 150. We resampled domains.
- **Markdown references.** Both readers returned text for all 388 pages. Spider won on 139 pages by word F1, lost on 195, and tied on 54. Larger wins outweighed more frequent losses. Each page counted equally. The approximate 95% interval across 305 sites was −0.0064 to +0.0315.
- **Labeled regions.** Spider won on 2,855 pages, lost on 2,516, and tied on 222. Each of 4,611 sites counted equally. The approximate interval was +0.0223 to +0.0347. Trafilatura returned one empty answer. Spider returned text throughout.

No reader reported an extraction error. Empty results and errors stay in the comparisons. For WCXB, a missing body scores zero word F1. Four-token F1 combines average precision and recall, with empty predictions omitted from precision. See the [WCXB scoring rules and attribution](../wcxb/readers64/#how-we-scored-the-pages) and [WebMainBench protocol](READERS.md). Intervals cannot account for tuning on known pages.

## Speed and memory

Spider finished first and retained less memory in each matched comparison with Trafilatura. Each pair received the same saved HTML in the same order. The speedup is the median ratio of paired elapsed times. Throughput medians use each reader’s own measurements.

| Warm workload | Spider pages/s | Trafilatura pages/s | Speedup | Spider PSS | Trafilatura PSS |
| --- | ---: | ---: | ---: | ---: | ---: |
| [330 articles](../wcxb/guides65/peer.json) | 470.1 | 27.3 | 17.3× | 14.2 MiB | 46.7 MiB |
| [295 articles](../wcxb/guides65/peer.json) | 562.3 | 29.5 | 19.7× | 17.1 MiB | 40.7 MiB |
| [150 articles](../wcxb/readers64/results65.json) | 869.9 | 36.8 | 24.8× | 6.8 MiB | 35.8 MiB |
| [388 mixed pages](../reader_throughput/retained65.json) | 314.9 | 17.1 | 18.8× | 44.1 MiB | 125.9 MiB |
| [128 sampled pages from the region study](efficiency65.json) | 724.3 | 31.6 | 23.5× | 7.9 MiB | 37.3 MiB |

Proportional set size (PSS) divides shared memory among the processes that use it. We sampled after processing pages. Peak use can be higher. Other jobs ran on this Linux host. The article comparisons sampled one benchmark worker at a time. The 388-page row includes the Python client and the native Spider worker together. The 128-page row uses JSON Lines workers on a fixed sample from 128 sites. These measurements exclude startup, downloading, and rendering.

For the 5,593 pages, we ran Spider again and reused verified Trafilatura counts. Both readers ran again on the timed sample. [Reproduce the full Trafilatura replay](PROSE.md#check-every-mixed-page-against-both-readers). The three WCXB comparisons and the 388-page comparison ran both readers on every page.

### Compare with Go Readability

On [150 articles](../wcxb/guides65/GO.md), both native workers returned plain text. Readeck Go Readability 2.1.3 scored 0.9544 word F1 and 0.9529 four-token F1. The word F1 difference was inconclusive. Go returned text on one page where Spider abstained. Spider finished 9.2× faster in the median pair and retained 6.5 MiB compared with 13.0 MiB for Go.

On [388 mixed pages](../reader_throughput/peer_go/results65.json), Spider returned Markdown and Go returned plain text. Go scored 0.8680 word F1 and 0.8513 four-token F1. Spider finished 10.2× faster, but Go retained less memory, 21.2 MiB against 27.3 MiB. These native workers exclude the Python client in the previous table. [Repeat the worker comparison](../reader_throughput/peer_go/).

## What changed from 0.64?

The [two recovered stories](../wcxb/guides65/) account for the entire improvement on 330 articles. The other 623 development and comparison articles stayed the same. Neither mixed reader changed any output in its sample.

The [ten-pair prose comparison](../reader_throughput/paired65.json) favored 0.64 in six pairs. Median paired baseline time divided by 0.65 time was 0.891. Median throughput fell from 359.2 to 325.5 pages/s. The article comparison also showed a slowdown on the 330 development pages. [Check the follow-up worker CPU measurements](../wcxb/guides65/#compare-worker-cpu-time) before estimating capacity.

## Verify the saved runs

Run these commands from the repository root with Python 3.12. The verifiers use the standard library and the checked-in counts, hashes, and timings.

```sh
a=benchmarks/reader_throughput
r=benchmarks/regions
c=benchmarks/wcxb/readers64
g=benchmarks/wcxb/guides65
python3 -IBS "$g/test_replay.py"
python3 -IBS "$g/replay.py" --verify "$g/results.json"
python3 -IBS "$g/test_peer.py"
python3 -IBS "$g/peer.py" --verify "$g/peer.json"
python3 -IBS "$g/test_repeat.py"
python3 -IBS "$g/repeat.py" --verify "$g/repeat.json"
python3 -IBS "$g/test_go_peer.py"
python3 -IBS "$g/go_peer.py" --verify "$g/go.json"
python3 -IBS "$c/compare.py" --verify "$c/results65.json"
python3 -IBS "$a/mixed.py" --pair 64-65 --verify "$a/mixed65.json"
python3 -IBS "$a/paired.py" --mixed "$a/mixed65.json" --pair 64-65 --verify "$a/paired65.json"
python3 -IBS "$r/development.py" --focus --verify "$r/focus65.json"
python3 -IBS "$r/compare_development.py" "$r/focus64.json" "$r/focus65.json"
python3 -IBS "$r/efficiency.py" --focus --reference "$r/focus65.json" --verify "$r/efficiency65.json"
python3 -IBS "$a/protocol.py" --all-known --prose --verify "$a/all65.json"
python3 -IBS "$r/compare_readers.py" "$a/all65.json" "$r/focus65.json"
python3 -IBS "$a/footprint.py" --report "$a/all65.json" --verify "$a/retained65.json"
python3 -IBS "$a/peer_go/compare.py" --reference "$a/all65.json" --verify "$a/peer_go/results65.json"
```

For new measurements, follow the [625-article instructions](../wcxb/guides65/), [150-article instructions](../wcxb/readers64/#verify-or-rerun), and [mixed-page instructions](READERS.md#run-the-comparison-again). Use one Spider 0.65 executable throughout. For comparisons between versions, supply the previous executable separately. Keep input HTML and raw text outside Git.
