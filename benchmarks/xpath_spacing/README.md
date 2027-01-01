# Check XPath spacing and line endings

Use `//p[last ( )]/@id` when you copy an expression with spaces around a function call. Spider treats the call like `last()`. Keep spaces inside quoted strings if you need an exact comparison.

For saved HTML, use `--repair-html` if the file mixes CRLF and LF. The full repair mode normalizes source line endings before decoding character references. A literal carriage return becomes a line feed. A written `&#13;` stays a carriage return.

```sh
printf '%s\n' '"<p id=a>   </p><p id=b> </p>"' | ./spider batch xpath "//p[text()='   ']/@id" --repair-html
```

Expect `{"ok":true,"values":["a"]}`. Use `normalize-space(.)=''` to match both paragraphs. For exact blank text, use an explicit closing tag with one text child. Mixed content, comments, and ambiguous opening tags can still cause spaces to collapse. [Check the parsing options](../../docs/query.md#match-spaces-and-line-breaks) before changing a saved workflow.

## Compare XPath results with lxml

The [saved cases](results.json) use lxml 6.1.1 as a reference. Each comparison checks the complete array in document order. A rejected expression counts separately from a valid query that returns the wrong result.

| Task | Selections | 0.60 matched | 0.60 wrong | 0.60 rejected | 0.61 matched |
| --- | ---: | ---: | ---: | ---: | ---: |
| Call a predicate function | 180 | 30 | 0 | 150 | 180 |
| Compare line endings in text and attributes | 24 | 6 | 18 | 0 | 24 |
| Compare a blank text node | 52 | 12 | 40 | 0 | 52 |
| Project direct or descendant text | 24 | 4 | 0 | 20 | 24 |
| Total | 280 | 52 | 58 | 170 | 280 |

The runner uses `batch xpath` for predicates, with full repair for blank text and line endings. Terminal `/text()` and `//text()` use `query` plans. Those projections return one string per element. The tests arrange one relevant text node per element so the grouping agrees with lxml. These results cover the generated cases, including repeated values in different orders. They don't measure general XPath conformance.

## Measure batch speed and memory

| Run | Pages | Input | 0.60 pages/s | 0.61 pages/s | Change | lxml pages/s | Peak MiB, 0.60 / 0.61 / lxml |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| [First](timing.json) | 1,024 | LF | 23,257 | 20,470 | -12.0% | 3,915 | 5.34 / 5.19 / 13.28 |
| [First](timing.json) | 1,024 | CRLF | 39,626 | 41,378 | +4.4% | 7,885 | 5.30 / 5.32 / 13.29 |
| [First](long.json) | 8,192 | LF | 49,153 | 53,872 | +9.6% | 17,857 | 5.29 / 5.25 / 13.30 |
| [First](long.json) | 8,192 | CRLF | 39,479 | 45,955 | +16.4% | 12,517 | 5.30 / 5.42 / 13.31 |
| [Repeat](repeat-1024.json) | 1,024 | LF | 40,593 | 41,599 | +2.5% | 8,063 | 5.43 / 5.14 / 13.29 |
| [Repeat](repeat-1024.json) | 1,024 | CRLF | 39,547 | 39,229 | -0.8% | 7,652 | 5.48 / 5.20 / 13.31 |
| [Repeat](repeat-8192.json) | 8,192 | LF | 38,247 | 54,014 | +41.2% | 15,812 | 5.37 / 5.17 / 13.30 |
| [Repeat](repeat-8192.json) | 8,192 | CRLF | 48,458 | 45,209 | -6.7% | 15,319 | 5.46 / 5.43 / 13.33 |

The first 8,192-page runs favored 0.61 for both inputs. The repeat with CRLF favored 0.60 by elapsed time. Throughput for 0.61 fell 6.7% on that repeat and 12% on the first short LF batch. The same host produced a wide spread across runs. Spider 0.61 processed more pages per second and had a lower observed peak than the Python command in every row. That comparison includes Python startup.

Each trial starts a fresh process with a single CPU. It reads the same JSON Lines input and writes an ordered ID per page. The document has 16 paragraphs and one matching ferry departure. The reader must parse HTML, normalize the label's whitespace, and return the expected ID. Every output must match before a trial counts.

The [runner](timing.py) compares optimized `spider batch xpath --repair-html` commands with a Python process using lxml and a compiled XPath. Both Spider versions accept the compact selector. The measured time includes process startup, imports, JSON input and output, HTML parsing, and extraction. Short runs give startup more weight. The results describe these commands on this Linux host. They can't isolate the cost of the XPath engine.

The runner checks one warmup per command and input, then runs the six possible command orders once each. It reports pages divided by median elapsed time and the median observed peak resident memory across six runs. It polls Linux `VmHWM` roughly every 2 ms. Samples can miss late allocations. Other work ran on separate CPUs on this shared machine.

### What did the optimization change?

The first 0.61 build checked the parsed children of every tag for blank text and indexed every attribute name. The optimized build uses the opening tag boundary to skip that check when the next byte starts ordinary text. It also skips indexing ordinary attribute names when the source span contains no character references.

The [three-build comparison](tune.json) uses 8,192 pages and all six execution orders twice. Each trial group runs all three Spider executables on one CPU. For each comparison we divide the earlier build's time by the optimized build's time within the same group, then report the median. Ratios above 1 favor the optimized executable.

| Line endings | 0.60 / optimized | Optimized wins | First 0.61 / optimized | Optimized wins |
| --- | ---: | ---: | ---: | ---: |
| LF | 1.062 | 8 of 12 | 1.142 | 10 of 12 |
| CRLF | 1.079 | 8 of 12 | 1.216 | 8 of 12 |

These ratios describe this workload. Check your own mix of blank fields, references, and line endings before assuming an improvement.

## Repeat the comparison

From the repository root, use Python 3.12, lxml 6.1.1 or 6.2.1, and the two release builds. Set `BEFORE` to the path of Spider 0.60.0. For timing on Linux, set `CPU` to an available logical CPU number. Use a new output file for each run.

```sh
d=benchmarks/xpath_spacing
python3 -IB "$d/compare.py" ./spider --before "$BEFORE" --output local-results.json
taskset -c "$CPU" python3 -IB "$d/timing.py" --before "$BEFORE" --spider ./spider --output local-timing.json
taskset -c "$CPU" python3 -IB "$d/timing.py" --before "$BEFORE" --spider ./spider --pages 8192 --output local-long.json
```

To compare all three Spider builds, set `ORIGINAL` to the release-mode executable built from [the first 0.61 repair](https://github.com/mstuart/blood-spider/commit/8cc6727) in a separate checkout. Both 0.61 builds report the same version. Use different executable paths. The report records their SHA-256 hashes.

```sh
taskset -c "$CPU" python3 -IBS "$d/tune.py" --previous "$BEFORE" --original "$ORIGINAL" --optimized ./spider --output local-tune.json
```

To check the recorded inputs and recalculate the totals without binaries or lxml, run these commands.

```sh
d=benchmarks/xpath_spacing
python3 -IBS "$d/compare.py" --verify "$d/results.json"
python3 -IBS "$d/timing.py" --verify "$d/timing.json"
python3 -IBS "$d/timing.py" --verify "$d/long.json"
python3 -IBS "$d/timing.py" --verify "$d/repeat-1024.json"
python3 -IBS "$d/timing.py" --verify "$d/repeat-8192.json"
python3 -IBS "$d/tune.py" --verify "$d/tune.json"
```
