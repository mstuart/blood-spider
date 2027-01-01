# Choose a reader for your pages

> **Dataset correction.** The [388-page WebMainBench sample](../webmain/) contains mixed layouts. Its style labels are empty. This study compares the prose reader on those pages and the focus reader on a separate set of 5,593 HTML-region pages. Neither score measures articles alone. The original numbers are unchanged.

Start with [the offline ferry example](../../examples/README.md#compare-readers-on-the-same-page). Compare the text, links and table cells that matter to you.

| If you need | Try | Watch for |
| --- | --- | --- |
| The body of one story | `prose --markdown` | Missing captions and secondary tables |
| Several sections on a busy page | `markdown --focus` | Lost labels and short sections |
| A broader region of the page | `markdown --main` | Menus, recommendations and repeated text |

## How much reference text survived?

On 388 pages, Spider led on mean word F1. Go Readability led on four-token F1. Trafilatura beat Spider on more individual pages, but Spider's larger gains lifted its mean.

| Prose reader | Word F1 by page | Four-token F1 by page |
| --- | ---: | ---: |
| [Spider 0.62 prose](../reader_throughput/all62.json) | 0.8707 | 0.8503 |
| [Go Readability 2.1.3](../reader_throughput/go62.json) | 0.8680 | 0.8513 |
| [Trafilatura 2.4.0](../reader_throughput/all62.json) | 0.8623 | 0.8426 |

Spider beat Trafilatura on word F1 on 137 pages, lost on 197 and tied on 54. The difference in means was +0.0084. The approximate 95% interval from −0.0102 to +0.0271 includes zero. A small lead on this set does not establish that Spider will perform better on new sites.

On mixed pages, the experimental reader scored higher on both measures. It returned scored text on every page. The broader `--main` reader improved over 0.61 on 1,639 pages, lost on 40 and tied on 3,914 by word F1.

| Mixed reader | Word F1 by site | Four-token F1 by site | Word F1 by page |
| --- | ---: | ---: | ---: |
| [Spider 0.62 focus](focus62.json) | 0.8465 | 0.8235 | 0.8481 |
| [Trafilatura 2.4.0](results.json) | 0.8180 | 0.7907 | 0.8199 |
| [Spider 0.62 main](main62.json) | 0.8102 | 0.7867 | 0.8115 |

Against Trafilatura, `--focus` won on 2,855 pages, lost on 2,516 and tied on 222 by word F1. The site difference was +0.0285 with an approximate 95% interval from +0.0223 to +0.0347. The [comparison script](compare_readers.py) groups paired errors by site and uses a normal approximation. These intervals describe sampling variation only. They cannot account for tuning on known pages.

## How fast were the readers?

The prose and mixed runs use different worker interfaces. Compare the two readers within a row. The time ratio is the median of paired Trafilatura time divided by Spider time. PSS is proportional set size. It divides shared memory among the processes that use it.

| Workload | Spider pages/s | Trafilatura pages/s | Time ratio | Spider retained PSS | Trafilatura retained PSS |
| --- | ---: | ---: | ---: | ---: | ---: |
| [388 pages, Python prose](../reader_throughput/all62.json) | 327.5 | 20.0 | 16.5× | 50.0 MiB | 71.6 MiB |
| [128 mixed pages, focus](efficiency62.json) | 706.3 | 29.4 | 24.7× | 7.8 MiB | 38.5 MiB |
| [128 mixed pages, main](main-efficiency62.json) | 765.9 | 31.6 | 20.8× | 8.8 MiB | 38.9 MiB |

Spider finished sooner in all six prose rounds and all four rounds of each mixed comparison. The focus run processed fewer pages per second than the main run. Both rates and retained memory vary with host load. These separate runs on a shared Linux machine do not measure peak memory, network time or browser rendering.

- The [prose memory report](../reader_throughput/retained62.json) takes the median after a second pass in four fresh process pairs. Spider includes the Python client and its native worker. Trafilatura runs in Python.
- The mixed runs use the same 128 pages from 128 sites selected by hash. Both workers read one page per JSON line. One complete warmup precedes four alternating timed pairs. The controller checks output hashes outside the timer. All replies matched the saved page results. We sampled the workers' PSS after each pass.
- In a [separate comparison with 0.61](../reader_throughput/paired62.json), 0.62 won five of ten prose rounds. Median throughput was 366.1 versus 362.9 pages/s. Treat that as a tie. [Ten prose scores improved, one fell and 377 tied](../reader_throughput/mixed62.json). The loss came from filtering a large serialized object that contained some reference text.

## What did we compare?

The prose run uses 388 WebMainBench pages on 305 sites from the [resident reader protocol](../reader_throughput/README.md). The mixed run uses [5,593 pages on 4,611 sites](PROTOCOL.md). These reference regions can include replies, tables and links outside a story. Both sets have been studied during development. [The training split](FOCUS.md) excludes sites from both sets.

The prose score averages over pages. The primary mixed score averages over sites, so a site with many pages still has one vote. Word F1 counts overlap with the reference and penalizes both omissions and extra words. Four-token F1 also rewards keeping nearby words together. Neither score verifies the accuracy of prices or the pairing of cells in a table.

All readers received the same saved HTML within each comparison. Spider and Trafilatura returned Markdown. We removed formatting before tokenization. The [Go adapter](../reader_throughput/go_comparison.py) scores plain text against the same prose references. The existing Go driver expects 1,018 slots. It receives 388 pages and 630 empty slots, which must return no text and are excluded from the score. This run measures Go accuracy only.

## Verify the numbers

From the checkout root, use Python 3.12. These commands read committed counts and digests without loading private HTML.

```sh
r=benchmarks/regions
a=benchmarks/reader_throughput
python3 -IBS "$a/go_comparison.py" --verify "$a/go62.json"
python3 -IBS "$a/protocol.py" --all-known --prose --verify "$a/all62.json"
python3 -IBS "$a/footprint.py" --report "$a/all62.json" --verify "$a/retained62.json"
python3 -IBS "$a/mixed.py" --pair 61-62 --verify "$a/mixed62.json"
python3 -IBS "$a/paired.py" --mixed "$a/mixed62.json" --pair 61-62 --verify "$a/paired62.json"
python3 -IBS "$r/development.py" --verify "$r/main62.json"
python3 -IBS "$r/development.py" --focus --verify "$r/focus62.json"
python3 -IBS "$r/compare_readers.py" "$a/all62.json" "$r/focus62.json"
python3 -IBS "$r/efficiency.py" --reference "$r/main62.json" --verify "$r/main-efficiency62.json"
python3 -IBS "$r/efficiency.py" --focus --reference "$r/focus62.json" --verify "$r/efficiency62.json"
```

## Run the comparison again

Use Linux, the [pinned reader environment](../reader_throughput/README.md) and the [region audit dependencies](EXPERIMENT.md). Set `py` to that Python interpreter, `pages` to the local WebMainBench 545 JSONL file and `full` to the authorized full JSONL or gzip file. Use a fresh directory. Leave the input files and raw output outside Git.

```sh
out=$(mktemp -d)
a=benchmarks/reader_throughput
r=benchmarks/regions
"$py" -B "$a/measure.py" --spider ./spider --corpus "$pages" \
  --prose --large-file --all-known --measure "$out/pages.json"
"$py" -B "$a/footprint.py" --report "$out/pages.json" --spider ./spider \
  --corpus "$pages" --measure "$out/retained.json"
"$py" -B "$r/development.py" --spider ./spider --full "$full" --run "$out/main.json"
"$py" -B "$r/development.py" --focus --spider ./spider --full "$full" --run "$out/focus.json"
"$py" -B "$r/efficiency.py" --focus --reference "$out/focus.json" \
  --spider ./spider --full "$full" --measure "$out/efficiency.json"
python3 -IBS "$r/compare_readers.py" "$out/pages.json" "$out/focus.json"
```

For Go, [build the pinned driver](../snippets/readers/readability-go/README.md). Set `go_reader` to that executable and run `"$py" -B "$a/go_comparison.py" --go "$go_reader" --corpus "$pages" --measure "$out/go.json"`. For the main reader timing, remove `--focus` from the efficiency command, use `"$out/main.json"` as the reference and choose a new output path.

The region comparison reuses the pinned Trafilatura counts for the full set. The timing run reads the same 128 saved pages with both engines again and checks Trafilatura's output hashes. To replay a full Spider region report with a different executable, use `--replay REPORT` in place of `--run NEW` and keep the corresponding reader flag.
