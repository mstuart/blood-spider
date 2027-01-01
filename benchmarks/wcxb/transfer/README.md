# Compare two readers on 92 other WCXB sites

Spider 0.67 scored higher on average across sites, even though Trafilatura 2.4.0 won more pages. **The difference in word F1 is uncertain.** The 95% interval for Spider minus Trafilatura runs from −0.0032 to +0.0735. Use your own examples before choosing a reader for a page type.

We [registered the screen](https://github.com/mstuart/blood-spider/commit/7c81f5c), screened 148 pages twice, then [froze the 102 qualifying pages and both readers](https://github.com/mstuart/blood-spider/commit/f894826f2a44db3d8a94d5c64399c1d9db804cde). Both screens produced identical manifests. We kept the [first full run](results.json) and the [repeat](repeat.json). Every page matched across runs, including both output hashes and all scores. Both readers returned text on every page, with zero errors, empty replies, or tokenless answers.

## Where did each reader do well?

Each site has equal weight. The same site can appear in more than one category. Higher F1 means more agreement with the reference text.

| Page type | Pages | Sites | Spider word | Trafilatura word | Spider four-token | Trafilatura four-token |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Documentation | 21 | 15 | 0.9407 | 0.9429 | 0.9158 | 0.9266 |
| Forums | 31 | 28 | 0.8046 | 0.7289 | 0.7652 | 0.6969 |
| Products | 1 | 1 | 0.8752 | 1.0000 | 0.8117 | 1.0000 |
| Services | 49 | 48 | 0.8399 | 0.8182 | 0.7889 | 0.7711 |
| **All sites** | **102** | **92** | **0.8460** | **0.8133** | **0.8026** | **0.7764** |

Spider won 46 pages on word F1 and lost 56, with no ties. Its larger gains outweighed more frequent losses. With equal weight per page, word F1 was 0.8481 vs 0.8181 and four-token F1 was 0.8061 vs 0.7811. A single product page tells us little about stores.

## What did each run cost?

Each pass compared the same HTML on one logical CPU. The last column gives the median of paired elapsed time ratios. Throughput uses median elapsed time per reader, so dividing the two rates can give a different result. Retained proportional set size (PSS) measures memory after work. Peak usage can be higher.

| Run | Spider pages/s | Trafilatura pages/s | Spider retained KiB | Trafilatura retained KiB | Trafilatura time / Spider time |
| --- | ---: | ---: | ---: | ---: | ---: |
| First | 708.9 | 36.1 | 10,327 | 35,476.5 | 20.15× |
| Repeat | 853.0 | 36.2 | 10,379 | 36,939 | 23.05× |

Spider finished first in all eight pairs. Timings varied on the shared host. The first screen invocation stopped at an import before reading input. We added the pinned Markdown package directory to the isolated interpreter's search path and ran both screens. No reader run needed a retry.

## What can this sample tell us?

This [protocol](PROTOCOL.md) measures transfer within WCXB. We kept these sites separate from the [253 development pages](../mixed_sites/). Earlier automated overlap checks processed the corpus, including these test records. Unrecorded reader use is possible. This is **not an independent corpus**. The [test article pool](../PROTOCOL.md) and [development article reserve](../../prospective/README.md) are exhausted. An independent article comparison needs new licensed sources and references.

## Verify the published runs offline

From the repository root, use Python 3.12. You can verify both summaries without the licensed inputs.

```sh
d=benchmarks/wcxb/transfer
for data in results repeat; do
  python3 -IBS "$d/compare.py" --manifest "$d/manifest.json" --plan "$d/freeze.json" --verify "$d/$data.json"
done
python3 -IBS - <<'PYTHON'
import json
from pathlib import Path
root = Path("benchmarks/wcxb/transfer")
first, repeat = [json.loads((root / file).read_bytes()) for file in ("results.json", "repeat.json")]
if first["rows"] != repeat["rows"]:
    raise ValueError("Transfer rows changed between runs")
PYTHON
```

## Check the tools without a corpus

Run from the repository root. Use Python 3.12 with [the benchmark dependencies](../../articles/requirements.txt), `markdown-it-py==4.0.0`, and `mdurl==0.1.2`. Set `py` to that interpreter. These tests use synthetic pages and tree entries.

```sh
d=benchmarks/wcxb/transfer
python3 -IBS "$d/test_compare.py"
"$py" -IB "$d/test_screen.py"
```

## Verify only the metadata

Use an offline, complete local Git mirror of [WCXB at the pinned revision](https://github.com/Murrough-Foley/web-content-extraction-benchmark/tree/c039d5ee9f5a3a984a0e167e63aacd04e76e78a9). Set `work` to its parent directory and name the mirror `wcxb`. This step needs Git with `--no-lazy-fetch` and the Python standard library.

```sh
python3 -IBS "$d/inventory.py" --wcxb "$work/wcxb"
```

The command reads Git tree entries and the pinned Spider article and collection manifests. It never opens WCXB HTML, labels, or the upstream index. Of 511 test pages, 257 are articles and 74 are listings or collections, including previous exclusions. Of the remaining 180, 32 share a stem with development. All 139 shared stems across the full tree have matching compressed HTML object IDs.

The output gives the revision, count, and three SHA-256 commitments. [The inventory code](inventory.py) checks the sorted ID list, the ID-to-HTML map, and the map from ID to the ordered pair of HTML and label Git object IDs. The hashes use compact, key-sorted JSON and preserve leading zeros. The HTML IDs identify compressed blobs.

## Reproduce the site audit

**This step reads candidate HTML and labels.** Use the sources and settings in the [registered protocol](PROTOCOL.md). Keep the study separate from the [previous mixed development comparison](../mixed_sites/README.md).

Prepare the licensed inputs, environment, and path variables from the [technical audit](../../technical/README.md#reproduce-the-selection), including its source and deployment blobs. Keep all data and reports outside the checkout. Disconnect from the network. Use new output paths for both passes.

```sh
for pass in first second; do
  "$py" -IB "$d/screen.py" --blobs "$work/blobs" --ispras "$work/russian.json" \
    --publishers "$archive" --full "$work/regions.jsonl.gz" \
    --webmain "$work/webmain.jsonl" --archive "$work/waddle.tar.gz" \
    --wcxb "$work/wcxb" --articles "$articles" --snippets "$snippets" \
    --readability "$readability" --dragnet "$dragnet" \
    --output "$work/transfer-$pass.json"
done
cmp "$work/transfer-first.json" "$work/transfer-second.json"
```

The audit checks the pinned index, test membership, and label types. It applies the [mixed-site quality rules](../mixed_sites/PROTOCOL.md) for UTF-8, a single registrable site, at least 36 reference tokens, and a 4 MiB JSON string limit. Source text must support at least 80% of reference words and 50% of four-token sequences, counting repetitions.

The [prior screen](../../legacy_news/screen.py) covers 15,030 historical records and all 46 technical candidates, counting each source once. The audit verifies each WCXB split and stem and checks the candidate bytes again before ignoring a self-match. It compares the 148 candidates separately against one another and against 14,928 external records, including exclusions. It also excludes the Rust documentation site.

The checks cover source, canonical, and Open Graph URLs, HTML and normalized reference hashes, and shared text. The [phrase check](../../daniel/audit_sites.py) looks for distinct, nonoverlapping 12-token reference blocks in sliding windows over reference and page text. At least three blocks and half the distinct blocks must match. Internal matches exclude both pages. Prior overlap excludes the entire candidate site.

Review the manifest's site and type counts, retained rows, and exclusion reasons. Preserve an empty result without substitution. Freeze the manifest, scoring code, dependencies, and reader binaries before any comparison. Neither command runs a reader.

The report records `l3s_gn1_checked: false`. The 621 [restricted L3S-GN1 records](../../legacy_news/PROTOCOL.md) require separate research authorization and a private audit. Other gaps include missing URLs, aliases, template reuse, third-party training, and annotation bias.

## Freeze the comparison before running readers

Stop if the reports differ or the selection is empty. Set `SPIDER` to the Spider 0.67.0 executable identified in the protocol. This step verifies the binary digest and records the manifest, program hashes, software versions, measurement settings, and scoring rules. It uses the standard library.

```sh
manifest="$work/transfer-first.json"
plan="$work/transfer-freeze.json"
python3 -IBS "$d/compare.py" --manifest "$manifest" --freeze "$plan" --spider "$SPIDER"
```

Commit the matched manifest and plan before extraction. Keep raw data outside Git. For measurement, use Linux with CPython 3.12.14 and the pinned packages. Set `CPU` to one available logical CPU. Choose a new report path and keep the network disconnected.

```sh
report="$work/transfer-results.json"
taskset -c "$CPU" "$py" -IB "$d/compare.py" --manifest "$manifest" --plan "$plan" \
  --spider "$SPIDER" --wcxb "$work/wcxb" --measure "$report"
```

Retain the first complete report. A timeout or inconsistent reply invalidates the run. Disclose interruptions before retrying. The summary lists absent page types separately and sets the paired interval to `null` for fewer than 10 sites.

## Verify and replay a report

Verification checks the frozen files and recomputes the summary from the recorded counts. It uses the standard library and never opens the corpus. Replay starts fresh workers, reads the retained test inputs, and checks both readers' counts, statuses, and output hashes. Elapsed time and memory can vary.

```sh
python3 -IBS "$d/compare.py" --manifest "$manifest" --plan "$plan" --verify "$report"
taskset -c "$CPU" "$py" -IB "$d/compare.py" --manifest "$manifest" --plan "$plan" \
  --spider "$SPIDER" --wcxb "$work/wcxb" --replay "$report"
```

WCXB © 2026 Murrough Foley, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). These tools derive subset counts and commitments. Check rights to third-party page material separately.
