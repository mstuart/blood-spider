# Screen WebMainBench HTML regions

For 0.70, [compare article and mixed-page readers](READERS70.md). The full region replay checks all 5,593 saved answers. The speed test uses 128 pages.

For 0.64, [compare labeled articles and mixed layouts](READERS64.md). See the paired results for Spider, Trafilatura, and Go Readability.

For 0.63, [check the two WebMainBench samples](PROSE.md).

For Spider 0.62, [compare the main and focus readers](READERS.md) or [rebuild the layout model](FOCUS.md).

For Spider 0.37, [review the layout changes and lost matches](LAYOUTS.md).

The [first comparison](RESULTS.md) covers 5,593 pages on 4,611 sites. Use the [selection plan](PROTOCOL.md) and steps below to reconstruct the cohort. To verify reader scores or repeat the comparison, follow the [experiment guide](EXPERIMENT.md).

The [source card](https://huggingface.co/datasets/opendatalab/WebMainBench/blob/5da0972e9b58d0c7891ae75053ced97c268f52e3/README.md) describes the region labels and lists Apache 2.0. Third-party pages may carry their own rights. Keep HTML, reference text and reader outputs outside Git. The manifest contains digests, counts, category labels and exclusion reasons.

The [0.61 main reader](main61.json) returned text on all 5,593 pages. Compare it with [prose and an optional second pass](../prose_regions/README.md#retry-empty-results-in-061) to decide which output to keep.

## Compare two saved development reports

Run from the repository root with Python 3.12. This check needs only the standard library and files in Git.

```sh
r=benchmarks/regions
python3 -I -B "$r/test_compare_development.py"
python3 -I -B "$r/compare_development.py" "$r/prototype.json" "$r/layouts.json"
```

The command verifies each [development report](LAYOUTS.md#reproduce-the-comparison) against the pinned first run and compares all pages, including reversions. JSON differences are the second report minus the first. `site_difference` averages each site's mean F1 change with equal weight. `page_difference` weights every page equally.

Check `regressions` for page IDs where word or four-token F1 fell or a match count dropped, even if F1 rose. `new_failures` lists pages that went from `ok` to `empty`, `error` or `timeout`. In the example, eight outputs changed. Six pages lost F1 and none lost matches.

## Check the audit

Use Python 3.12 with the [pinned environment](../articles/requirements.txt). These tests use synthetic HTML and require no downloads.

```sh
"$py" -I -B benchmarks/regions/test.py
```

## Screen the full release

Follow the [DAnIEL audit setup](../daniel/README.md#reproduce-the-audit) for the earlier corpora and path variables. Keep `$work/webmain.jsonl` as the earlier 545-page file. Download the full source separately. The reader accepts plain JSONL or a gzip stream. This Bash command avoids a second uncompressed copy on disk.

```bash
set -o pipefail
rev=5da0972e9b58d0c7891ae75053ced97c268f52e3
base="https://huggingface.co/datasets/opendatalab/WebMainBench/resolve/$rev"
curl -fsSL "$base/webmainbench.jsonl" | gzip -1 > "$work/regions.jsonl.gz"
"$py" -I -B benchmarks/regions/screen.py \
  --full "$work/regions.jsonl.gz" --webmain "$work/webmain.jsonl" \
  --archive "$work/waddle.tar.gz" --wcxb "$work/wcxb" \
  --articles "$articles" --snippets "$snippets" --readability "$readability" \
  --dragnet "$dragnet" --output "$work/regions.json"
```

The audit checks 1,354,734,941 uncompressed bytes against the [pinned file metadata](https://huggingface.co/api/datasets/opendatalab/WebMainBench/tree/5da0972e9b58d0c7891ae75053ced97c268f52e3). Expect SHA-256 `85765fe798f07c14eb1c92945046eaa56e0da59663f70b9c498647d7dfd78884`. The audit streams the file in multiple passes and keeps the overlap index in memory. It never fetches a URL, executes page scripts or scores a reader.

The manifest keys are SHA-256 digests of the source track IDs. Its column names define the retained rows. The membership commitment hashes the retained mapping encoded as compact, key-sorted JSON. Keep the manifest and inputs unchanged for the reader freeze.
