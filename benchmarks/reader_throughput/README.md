# Compare resident Python Markdown readers

Measure how quickly a Python application can turn saved HTML into main-content Markdown, and how much of the reference text each reader recovers. The workload includes 97 mixed pages from 84 sites in the [known WebMainBench groups](../webmain/). These pages have already been used for development. The source has no article labels. Results apply to these inputs, reader settings and host.

## What happened on these pages

Across [six paired rounds](results.json), Spider 0.38 finished first in all six. The median ratio of Trafilatura time to Spider time was 13.97. Spider rejected one page and recovered fewer reference words overall. All 97 attempts count in every round and in the quality scores.

| Warm Python reader | Median attempts/s | Returned Markdown | Word F1 | Four-token F1 |
| --- | ---: | ---: | ---: | ---: |
| Spider 0.38, main Markdown | 386.25 | 96 of 97 | 0.8132 | 0.7916 |
| Trafilatura 2.4.0, Markdown | 27.04 | 97 of 97 | 0.8275 | 0.8091 |

The rejected page contained 2,916,924 HTML bytes. Its 3,053,429-byte JSON string fit the 4 MiB frame, but the default reader stopped at the 2 MiB HTML limit. The session returned `limit`. For a saved page that size, use `spider markdown page.html --main --large-file`. This comparison measures warm calls on one machine and includes the time to reject the large page. It does not measure fetching, cold starts or processing a full archive.

## Can the worker process all 97?

Yes. In the [0.39 repeat with `--large-file`](large.json), both readers returned Markdown on all 97 pages. The previous 96 successful Spider outputs and all 97 Trafilatura outputs matched their earlier hashes. On the 2,916,924-byte page, Spider recovered 103,264 reference words and Trafilatura recovered 79. This one page explains the entire change in Spider's mean score.

| Warm Python reader | Median pages/s | Word F1 | Four-token F1 |
| --- | ---: | ---: | ---: |
| Spider 0.39, main Markdown with larger inputs | 268.63 | 0.8229 | 0.8011 |
| Trafilatura 2.4.0, Markdown | 24.83 | 0.8275 | 0.8091 |

Spider finished sooner in each of six pairs. The median paired time ratio was 12.02. Trafilatura still led on both mean text scores. Spider took 305 to 663 ms per round, so the absolute rates varied considerably. These are separate experiments on a shared host with different workloads on the largest page. Use the within-run comparison when choosing a reader.

## Should I use the article reader for mixed pages?

Use `markdown_session(main=True, large_file=True)` when you need a result from a mix of layouts. If you want just the paragraphs in a story, try `prose_session(markdown=True, large_file=True)` and check for empty or rejected pages.

Here is the [0.45 article run](prose.json) on the same 97 inputs. Both Python readers stayed open. Spider completed all six rounds faster, with a median paired time ratio of 9.03. The timings include four empty replies and one `limit` response on every pass. Trafilatura returned text on those five pages and had higher average overlap.

| Warm Python reader | Median attempts/s | Returned Markdown | Word F1 | Four-word F1 |
| --- | ---: | ---: | ---: | ---: |
| Spider 0.45, article Markdown | 266.25 | 92 of 97 | 0.7619 | 0.7382 |
| Trafilatura 2.4.0, Markdown | 27.56 | 97 of 97 | 0.8275 | 0.8091 |

A single page with deeply repeated emphasis hit the Markdown depth limit despite containing only 87,975 bytes of HTML. On that page the text reader returned a body. Main Markdown returned output on all five problem pages in a separate check. No fallback ran in the timed loops. The shared host hit its CPU quota during this run. Compare each pair within a run and include the cost of any retries in your own workload.

## What happened to the rejected page?

In the [0.46 repeat](prose46.json), Spider removed repeated emphasis in a deeply nested paragraph and returned 2,398 words on that page. Of those, 2,172 matched the 2,184 reference words. All 96 other Spider results and all 97 Trafilatura results matched the previous digests and statuses. The four empty replies were on pages where a form wrapped the story.

| Warm Python reader | Median attempts/s | Returned Markdown | Word F1 | Four-word F1 |
| --- | ---: | ---: | ---: | ---: |
| Spider 0.46, article Markdown | 433.50 | 93 of 97 | 0.7716 | 0.7479 |
| Trafilatura 2.4.0, Markdown | 25.75 | 97 of 97 | 0.8275 | 0.8091 |

We pinned both readers to one logical CPU on the same shared host for this repeat. Spider finished first in six pairs. The median of the paired elapsed-time ratios was 17.46. The earlier run used the default CPU affinity, and both runs experienced CPU throttling. The difference in rates between runs cannot establish a speedup between releases.

## How much memory stayed resident?

The [Linux sampler](footprint.py) starts each reader in a fresh Python process, alternates which runs first across four pairs and sends identical HTML from a separate controller. After the first reply, the warmup and the second pass, the controller reads `smaps_rollup` from each live process. The Spider total includes both Python and its native worker. Neither reader retains the controller's corpus. The sampler checks each status and output digest against the timed report.

Each value below is the median across four fresh processes or process groups, in MiB. Proportional set size (PSS) apportions shared pages among the processes using them. Summed resident set size (RSS) can count shared pages twice. These snapshots describe memory retained between calls. They miss transient peaks.

| Run | Reader | First reply PSS | Warm PSS | Second pass PSS | Second pass RSS |
| --- | --- | ---: | ---: | ---: | ---: |
| [0.45](retained45.json) | Spider | 18.1 | 40.4 | 41.2 | 45.3 |
| 0.45 | Trafilatura | 32.0 | 58.3 | 57.8 | 63.3 |
| [0.46](retained46.json) | Spider | 18.25 | 40.5 | 41.3 | 45.2 |
| 0.46 | Trafilatura | 32.3 | 60.8 | 60.8 | 65.5 |

Spider retained less memory in these runs, but it returned fewer articles. A retry with a second reader changes both the memory requirement and the time per page. Background processes and the allocator also affect the samples.

## Repeat or check a run

Start at the repository root. Use a local copy of the [pinned WebMainBench JSONL](../webmain/), a release build of Spider and Python 3.12 with the [existing dependencies](../articles/requirements.txt), markdown-it-py 4.0.0 and mdurl 0.1.2. Set `py` to that interpreter's path. Keep network access disabled. The runner reads local files and passes HTML strings without URLs, JavaScript or browser rendering.

```sh
r=benchmarks/reader_throughput
python3 -IB "$r/test.py"
"$py" -IB "$r/measure.py" --spider ./spider --corpus "$work/webmain.jsonl" \
    --measure "$work/readers.json"
python3 -IB "$r/protocol.py" --verify "$work/readers.json"
"$py" -IB "$r/measure.py" --spider ./spider --corpus "$work/webmain.jsonl" \
    --replay "$work/readers.json"
```

Use a fresh output path. Add `--smoke` to the last three commands for a four-page functional check with two rounds. Keep smoke timings separate. The tests and verifier use only the standard library and checked-in files. The verifier reconstructs sample membership, reader order, output commitments, timing summaries and scores. It cannot authenticate the host or elapsed times. Replay runs both readers once after the startup probe and compares every page's status, token counts, overlaps and output digest. It skips the timed rounds.

To replay the complete comparison with Spider 0.39, run the following commands. Use the same `--large-file` option with `--measure` to record a new run. Older reports omit that option and replay with the default limit.

```sh
python3 -IB "$r/protocol.py" --verify "$r/large.json"
"$py" -IB "$r/measure.py" --spider ./spider --corpus "$work/webmain.jsonl" \
  --large-file --replay "$r/large.json"
```

Use `--prose` for the article reader. Keep the flag for verification and replay. Both commands check the recorded reader mode.

```sh
python3 -IB "$r/protocol.py" --prose --verify "$r/prose.json"
"$py" -IB "$r/measure.py" --spider ./spider --corpus "$work/webmain.jsonl" \
  --prose --large-file --replay "$r/prose.json"
```

For 0.46, replace `prose.json` with `prose46.json`. On Linux, choose an available CPU number and prefix the timed command with `taskset -c` followed by that number. We used CPU 2.

To check the memory reports, run the following commands. The measurement needs the exact binary and Python client recorded for the timing run. When testing another build, create its timing report first with `--measure`, `--prose` and `--large-file`, then pass that new file to `--report`.

```sh
python3 -IBS "$r/test_footprint.py"
python3 -IBS "$r/footprint.py" --report "$r/prose.json" --verify "$r/retained45.json"
python3 -IBS "$r/footprint.py" --report "$r/prose46.json" --verify "$r/retained46.json"
"$py" -IB "$r/footprint.py" --report "$r/prose46.json" --spider ./spider \
  --corpus "$work/webmain.jsonl" --measure "$work/memory.json"
```

## Sample by input size

Check the corpus hash, all 545 page IDs and the input and reference hashes for the 388 known pages before invoking either reader. Count UTF-8 bytes in each Python client's JSON string frame, with `ensure_ascii=False` and excluding the line terminator. The report stores the 388 lengths in ascending order of ID digest. The verifier pins the SHA-256 of this compact JSON array. Every frame fits the 4 MiB limit. Each call sends just one page.

Sort pages by length, breaking ties by ID digest. Divide the sorted pages into adjacent groups of four. In each group take the page with the lowest SHA-256 of `reader-throughput/1/` followed by the lowercase hex ID digest. This keeps a range of page sizes while bounding repeated conversions. We chose one in four after a small runtime pilot. The choice within each group uses no extraction results. The 97 frames total 16,515,803 bytes and the largest is 3,053,429 bytes.

## Time the calls

Both readers run sequentially in one Python harness. Spider uses the checked-out binding with one `Spider(binary).markdown_session(main=True)` worker and `markdown_many([html])` per page. Trafilatura 2.4.0 uses the imported `extract(html, output_format="markdown", include_comments=False)` function per page.

- Record one observation per reader from import through the first reply on the same page, including worker launch for Spider. Spider goes first. The interpreter is already running, the CLI version has been checked and imports may share cached modules. These are startup observations only.
- Warm both readers on every selected page. Sort by SHA-256 of the decimal round number, a slash and the ID digest. Use round zero for warmup and its first page for startup.
- Run six paired rounds, numbered one through six. Both readers see the same page order within each pair. Spider goes first in odd rounds and second in even rounds. Use wall-clock nanoseconds for each entire loop including Python calls, Spider framing, IPC, decoding and collecting replies. Exclude input preparation, hashing, scoring and shutdown. Check each reply against the warmup output outside the timer.
- Report medians of individual elapsed times and of individual page rates. Compute the Trafilatura time divided by the Spider time within each pair, then take the median. A ratio above one means Spider finished sooner. Rates include all attempted pages. Review failures and accuracy alongside speed. Repeated passes over resident data can benefit from caching and shift with host load.

## Check output and accuracy

Use the original [Markdown text projection and scoring](../webmain/MEASUREMENT.md#score-the-text) for both readers and the references. Average word and consecutive four-token F1 over all sampled pages, weighting each once. Zero-token outputs score zero. Count empty strings, Trafilatura `None` and Spider page errors explicitly. A malformed reply, exception, missing page, changed output or failed session shutdown stops the run. Text overlap does not check links, formatting or table geometry.

For each ID and reader, the row holds predicted token count, word matches, four-token matches, status and SHA-256 of the Markdown including whitespace. Missing values use the digest of the empty string with their own status. Startup and round commitments hash the ordered list of ID, status and Markdown digest triples as compact JSON. The report also counts differences against archived Trafilatura rows and records binary and binding hashes. It contains no source pages, references or reader text.
