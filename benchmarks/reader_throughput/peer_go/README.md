# Compare warm Spider and Go Readability workers

This offline benchmark compares the time and memory needed to extract article bodies from 388 known [WebMainBench development pages](../../webmain/) on 305 sites. The two workers produce different formats.

| Worker | Output |
| --- | --- |
| Spider `batch prose --markdown --large-file` | Markdown |
| [Readeck Go Readability v2.1.3](../../snippets/readers/readability-go/) with the default parser and no page URL | Plain text from `Article.RenderText` |

Use the results to compare these two extraction paths on the same host. The corpus includes mixed layouts and has no article labels. These pages have already informed development.

## Run the comparison

Start at the repository root on Linux amd64. Use Go 1.27.5 with the [pinned modules](../../snippets/readers/readability-go/go.mod) already cached. Set `py` to a Python 3.12 interpreter with `lxml==6.2.1`, `markdown-it-py==4.0.0`, and `mdurl==0.1.2`. Set `corpus` to your licensed local copy of `WebMainBench_545.jsonl` and `CPU` to one available logical CPU.

Use the Spider executable that produced the [all-page prose Markdown reference](../#repeat-or-check-a-run). If you built your own executable, supply the corresponding reference with `--reference`. Disconnect from the network before running the benchmark.

```sh
work=$(mktemp -d)
r=benchmarks/reader_throughput
(
  cd benchmarks/snippets/readers/readability-go
  GOMAXPROCS=1 CGO_ENABLED=0 GOPROXY=off go build -mod=readonly -trimpath \
    -buildvcs=false -o "$work/worker" ../../../reader_throughput/peer_go/worker.go
)
taskset -c "$CPU" "$py" -B "$r/peer_go/compare.py" \
  --reference "$r/all64.json" --spider ./spider --go "$work/worker" \
  --corpus "$corpus" --measure "$work/results.json"
python3 -IBS "$r/peer_go/compare.py" --reference "$r/all64.json" --verify "$work/results.json"
python3 -IBS "$r/peer_go/test_compare.py"
```

For a four-page check, add `--smoke` to both `compare.py` commands and choose a fresh report path. This runs one timed pair.

## Read the report

The controller encodes each HTML page once as a UTF-8 JSON string followed by a newline. It sends one page at a time and waits for a single JSON reply with `ok` and either `markdown` or `text`. Both persistent workers see the same frames in the same [deterministic order](../#time-the-calls) within a pair. The Go worker uses `GOMAXPROCS=1`.

The first pair warms both workers. Four timed pairs follow, each with a new page order. Spider runs first in pairs 1 and 3. Wall time includes pipe transfers, extraction, reply encoding, and collection of the raw reply lines. It excludes startup, request encoding, controller decoding, scoring, and shutdown. A median paired Go time divided by Spider time above 1 means Spider finished sooner in the median pair.

The controller samples Linux `smaps_rollup` immediately after each pass. The report gives median resident set size (RSS) and proportional set size (PSS) across the four timed passes. PSS divides shared pages among the processes that map them. These snapshots cover only the worker and can miss peaks during extraction. Runtime garbage collection can change the amount retained between passes.

The harness checks word and four-token match counts and status against [Go's archived results](../go62.json) and the Spider reference. It also checks Spider's exact output hashes. Both references contain only successful replies. A missing, empty, rejected, or changed reply stops the run. The report stores hashes instead of page text. Each pass commits to the ordered list of page IDs and output hashes. Verification checks those lists and recomputes the summary without the corpus. It cannot independently confirm the original clock or memory readings.
