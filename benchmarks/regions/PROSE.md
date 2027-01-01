# Choose between prose and focus in Spider 0.63

> **Dataset correction.** The [388-page WebMainBench sample](../webmain/) contains mixed layouts. Its style labels are empty. This study compares the prose reader on those pages and the focus reader on a separate set of 5,593 HTML-region pages. Neither score measures articles alone. The original numbers are unchanged.

Use `prose --markdown` for the body of one story. Try [the corrected timetable](../../examples/README.md#read-a-timetable-with-a-correction) to see which cells it keeps. For a page that mixes several useful sections and unrelated links, try [`markdown --focus`](../../docs/pages/api.md#choose-a-markdown-reader).

## Where did the readers differ?

| Saved pages | Spider word F1 | Trafilatura word F1 | Spider four-token F1 | Trafilatura four-token F1 |
| --- | ---: | ---: | ---: | ---: |
| [388 pages, prose](../reader_throughput/all63.json) | 0.8723 | 0.8623 | 0.8521 | 0.8426 |
| [5,593 pages, focus](focus63.json) | 0.8465 | 0.8180 | 0.8235 | 0.7907 |

The prose row gives every page one vote. The mixed row gives every site one vote. Word F1 penalizes omissions and extra words. Four-token F1 also rewards keeping nearby words together. [Go Readability 2.1.3](../reader_throughput/go62.json) scored 0.8680 and 0.8513 on the same pages. The four-token difference between Spider and Go is less than 0.001. We measured Go accuracy only.

**Prose reader.** Spider beat Trafilatura 2.4.0 on 138 pages by word F1, lost on 196 and tied on 54. Larger gains on fewer pages gave Spider the higher mean. These pages come from 305 sites. The mean difference was +0.0100. The approximate 95% interval from −0.0087 to +0.0287 includes zero.

**Mixed pages.** On 4,611 sites, Spider's advantage averaged 0.0285 in word F1. The approximate 95% interval was +0.0223 to +0.0347. The reader won on 2,855 pages, lost on 2,516 and tied on 222. All 5,593 outputs matched [0.62](focus62.json) byte for byte. We reran Trafilatura 2.4.0 on the same scrubbed inputs. All 5,593 statuses, counts and output hashes matched the [original report](results.json), including one empty answer.

Both sets informed development. The [model training split](FOCUS.md) excludes their sites. The intervals describe variation across sites and cannot correct for development choices. Neither result establishes a ranking on unseen sites.

## Did the readers keep their speed and memory advantages?

Spider finished first in all six prose rounds and all four mixed rounds. Each pair used the same inputs in the same order. We alternated reader order. The time ratio is the median of paired Trafilatura time divided by Spider time.

| Warm workload | Spider pages/s | Trafilatura pages/s | Time ratio | Spider PSS | Trafilatura PSS |
| --- | ---: | ---: | ---: | ---: | ---: |
| [388 pages, prose](../reader_throughput/all63.json) | 383.0 | 22.7 | 17.7× | 53.2 MiB | 117.8 MiB |
| [128 pages, focus](efficiency63.json) | 877.2 | 38.5 | 23.5× | 10.9 MiB | 38.5 MiB |

The [prose memory comparison](../reader_throughput/retained63.json) measures the Python client and native Spider worker together against the Trafilatura Python process. We sampled retained proportional set size (PSS) after a second pass in four fresh pairs. PSS divides shared memory among the processes using it.

The mixed run used the same hash-selected sample of 128 pages from 128 sites for both workers. It timed one JSON line per request and reply, then sampled worker PSS after each pass. All timed results matched the archived output hashes. We measured speed separately from the full accuracy replay.

Spider's retained PSS was higher than in the [0.62 runs](READERS.md#how-fast-were-the-readers), which recorded 50.0 MiB for prose and 7.8 MiB for focus. These were separate runs on a shared Linux host. The measurements do not isolate the cause of the change. They exclude browser rendering and network time and do not measure peak memory.

## What changed from 0.62?

[Two prose outputs changed](../reader_throughput/mixed63.json). The remaining 386 matched byte for byte. Both changed pages improved on both scores. Neither became an exact match.

| Page ID prefix | What the reader recovered | Word F1 before | Word F1 after |
| --- | --- | ---: | ---: |
| `2336beb533` | A paper's discussion with linked citations | 0.5636 | 0.8008 |
| `619bc1df3a` | Short cells and linked labels in a wide table | 0.5759 | 0.9608 |

The [direct timing comparison](../reader_throughput/paired63.json) alternated 0.62 and 0.63 over the 388 pages. Spider 0.63 finished first in seven of ten rounds. It took less worker CPU time in eight. Median throughput rose from 380.4 to 419.2 pages per second in this run. The host was shared, so compare paired runs before attributing a speed change to the reader.

## Verify the results

From the repository root, run these checks with Python 3.12. The commands use the saved reports and require no page downloads.

```sh
a=benchmarks/reader_throughput
r=benchmarks/regions
python3 -IBS "$a/protocol.py" --all-known --prose --verify "$a/all63.json"
python3 -IBS "$a/footprint.py" --report "$a/all63.json" --verify "$a/retained63.json"
python3 -IBS "$a/mixed.py" --pair 62-63 --verify "$a/mixed63.json"
python3 -IBS "$a/paired.py" --pair 62-63 --mixed "$a/mixed63.json" --verify "$a/paired63.json"
python3 -IBS "$r/development.py" --focus --verify "$r/focus63.json"
python3 -IBS "$r/compare_development.py" "$r/focus62.json" "$r/focus63.json"
python3 -IBS "$r/compare_readers.py" "$a/all63.json" "$r/focus63.json"
python3 -IBS "$r/efficiency.py" --focus --reference "$r/focus63.json" --verify "$r/efficiency63.json"
```

### Check every mixed page against both readers

Follow the [local setup instructions](READERS.md#run-the-comparison-again) on Linux x86-64. Set `py` to the pinned Python interpreter and `full` to the local WebMainBench archive. Build Spider 0.63 in the repository root. Keep the reference pages and reader output outside the repository.

```sh
r=benchmarks/regions
"$py" -B "$r/development.py" --focus --spider ./spider --full "$full" --replay "$r/focus63.json"
"$py" -B "$r/replay_peer.py" --full "$full"
```

The first command checks Spider. The second runs only Trafilatura, so you can verify its scores without installing older Spider releases. Both commands check each page's status, token counts and output hash. They stop on a mismatch. If your host limits the number of processes, add `--serial` to the second command. Spider checks one page at a time and still isolates each Trafilatura call with the original timeout. Use the [paired timing commands](READERS.md#run-the-comparison-again) to measure speed separately.
