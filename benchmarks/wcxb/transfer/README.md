# Screen WCXB test sites for a future comparison

WCXB has **148 possible mixed test pages** after accounting for earlier selections and shared IDs. This count comes from tree metadata. The page types, number of sites, and number of qualifying pages remain unknown. The [protocol](PROTOCOL.md) describes the proposed comparison. No selection or reader comparison has been run here on those pages.

Earlier automated overlap checks processed the corpus, including these test records. Unrecorded reader use is possible. A future comparison could measure transfer to other sites within WCXB. It cannot establish performance on an independent corpus. The [test article pool](../PROTOCOL.md) and [development article reserve](../../prospective/README.md) are exhausted. An independent article comparison needs new licensed sources and references.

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

## Run a future site audit

**This step reads candidate HTML and labels.** First register the sources, screen, later measurement plan, and handling of missing prior records. Include any additional development sources discovered before registration. Keep the study separate from the [previous mixed development comparison](../mixed_sites/README.md).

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
