# Choose a reader for articles and mixed pages

For a story, start with `article --text`. For a page that mixes directions, tables, and unrelated links, try [`markdown --focus`](../../examples/README.md#compare-readers-on-the-same-page). For a story body with links and headings, use `prose --markdown`.

**Which results apply to articles?** Only WCXB labels articles in this comparison. Earlier reports described the 388-page WebMainBench sample as articles. [The source has no style labels](../webmain/). Both WebMainBench samples contain mixed layouts. The correction changes how to interpret the scores.

## How much text did each reader recover?

Word F1 penalizes omissions and extra words. Four-token F1 also rewards preserving groups of nearby words. Higher scores are better. Compare readers within a row. The datasets use different references, tokenization, and averaging rules.

| Saved pages and Spider mode | Spider word F1 | Trafilatura word F1 | Spider four-token F1 | Trafilatura four-token F1 |
| --- | ---: | ---: | ---: | ---: |
| [150 WCXB articles](../wcxb/readers64/) · `article` | 0.9553 | 0.9681 | 0.9557 | 0.9609 |
| [388 pages with Markdown references](../reader_throughput/all64.json) · `prose` | 0.8749 | 0.8623 | 0.8547 | 0.8426 |
| [5,593 pages with labeled regions](focus64.json) · `focus` | 0.8465 | 0.8180 | 0.8235 | 0.7907 |

- **Articles.** Trafilatura 2.4.0 had higher mean word F1. Spider 0.64 matched 34 complete token sequences and Trafilatura matched 25. Spider returned one empty answer. Trafilatura returned none. The paired 95% bootstrap interval for the word F1 difference was −0.0364 to +0.0053 across 143 domains.
- **Markdown references.** Each page counted equally. Spider won on 139 pages by word F1, lost on 195, and tied on 54. Larger gains on fewer pages gave Spider the higher mean. The approximate 95% interval across 305 sites was −0.0064 to +0.0315. Both readers returned text on every page.
- **Labeled regions.** Each of 4,611 sites counted equally. Spider won on 2,855 pages, lost on 2,516, and tied on 222. The approximate 95% interval was +0.0223 to +0.0347. Spider returned text on every page. Trafilatura returned one empty answer.

No reader reported an extraction error in the table above. WCXB and both WebMainBench sets have been evaluated before. We used WebMainBench for development. The [layout model](FOCUS.md) excluded its two evaluation groups' sites from training. The intervals describe variation across sites. They cannot account for tuning on known pages.

## How fast were the readers?

Each pair used the same saved HTML in the same order. The ratio is the median of paired elapsed times, with Trafilatura time divided by Spider time. The separate throughput medians need not give the same ratio.

| Warm workload | Spider pages/s | Trafilatura pages/s | Ratio | Spider PSS | Trafilatura PSS |
| --- | ---: | ---: | ---: | ---: | ---: |
| [150 articles](../wcxb/readers64/results.json) | 596.5 | 34.6 | 18.4× | 9.3 MiB | 35.4 MiB |
| [388 Markdown references](../reader_throughput/retained64.json) | 317.3 | 20.8 | 15.4× | 48.2 MiB | 131.5 MiB |
| [128 sampled pages with labeled regions](efficiency64.json) | 760.3 | 37.6 | 21.4× | 10.9 MiB | 37.5 MiB |

Proportional set size (PSS) divides shared memory among processes. The WCXB row uses isolated worker readings. The 388-page row includes the Python client and native Spider process together, sampled after two passes in four fresh pairs. The 128-page row samples JSON Lines workers on a fixed selection from 128 sites. Timing excludes startup, network requests, and browser rendering. Retained memory can be lower than peak memory.

### What about Go Readability?

[Readeck Go Readability 2.1.3](../reader_throughput/go62.json) scored 0.8680 word F1 and 0.8513 four-token F1 on the same 388 mixed pages. It returned plain text on all 388. Spider returned Markdown. The [four-pair comparison](../reader_throughput/peer_go/results64.json) used two persistent native workers on one CPU. It excludes controller decoding and scoring.

| Worker | Pages/s | Retained PSS |
| --- | ---: | ---: |
| Spider prose | 638.2 | 28.8 MiB |
| Go Readability | 61.9 | 21.1 MiB |

Spider finished first in all four pairs. The median time ratio was 10.3×. Go retained 7.7 MiB less. These workers use a different interface from the Python clients above. [Reproduce the Go comparison](../reader_throughput/peer_go/).

## What changed from 0.63?

An archive of linked summaries can occupy one cell in a layout table. Previously, a short note outside that cell could suppress the entire archive. Spider now checks whether the summaries occupy a separate cell and dominate the layout. [Regression tests](../../src/prose_linked_entries_tests.blood) cover nearby notes, competing paragraphs, repeated links, and recommendations.

Only [one of the 388 outputs](../reader_throughput/mixed64.json) changed. On page `9ea29b581…`, Spider matched 1,680 reference words, up from seven, and returned 21 extra words. It recovered 1,677 four-token sequences, up from zero. All [5,593 focus outputs](focus63.json) matched the prior run byte for byte. The region comparison reuses [verified Trafilatura counts](results.json). We reran both readers on the timed sample.

In a [direct ten-pair test](../reader_throughput/paired64.json), Spider 0.64 finished first in four pairs. The median paired time ratio was 0.988, about 1.2% slower on this shared host. Its separate throughput median rose from 388.9 to 392.6 pages/s. These timings provide little evidence of a speed change either way.

## Verify the measurements

Run these commands from the project root with Python 3.12. They need only the reports in Git.

```sh
a=benchmarks/reader_throughput
r=benchmarks/regions
c=benchmarks/wcxb/readers64
python3 -IBS "$c/test_compare.py"
python3 -IBS "$c/compare.py" --verify "$c/results.json"
python3 -IBS "$a/peer_go/test_compare.py"
python3 -IBS "$a/protocol.py" --all-known --prose --verify "$a/all64.json"
python3 -IBS "$a/mixed.py" --pair 63-64 --verify "$a/mixed64.json"
python3 -IBS "$a/paired.py" --mixed "$a/mixed64.json" --pair 63-64 --verify "$a/paired64.json"
python3 -IBS "$r/development.py" --focus --verify "$r/focus64.json"
python3 -IBS "$r/compare_development.py" "$r/focus63.json" "$r/focus64.json"
python3 -IBS "$r/compare_readers.py" "$a/all64.json" "$r/focus64.json"
python3 -IBS "$r/efficiency.py" --focus --reference "$r/focus64.json" --verify "$r/efficiency64.json"
python3 -IBS "$a/footprint.py" --report "$a/all64.json" --verify "$a/retained64.json"
python3 -IBS "$a/peer_go/compare.py" --reference "$a/all64.json" --verify "$a/peer_go/results64.json"
```

For fresh measurements, follow the [WCXB steps](../wcxb/readers64/#verify-or-rerun) and [WebMainBench instructions](READERS.md#run-the-comparison-again) with the matching executable. To recheck every Trafilatura region result, run [the separate replay](PROSE.md#check-every-mixed-page-against-both-readers). The comparison script retains the JSON key `articles` for compatibility. It identifies the 388-page prose run.
