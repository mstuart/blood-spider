# Freeze the first region comparison

The [protocol](PROTOCOL.md) defines one primary comparison. Measure Spider 0.33.0 against Trafilatura 2.4.0 on all selected sites. Spider 0.32.0 is the secondary comparator. Reproduce the [selection](README.md) and compare the manifest before any reader sees a page. Keep the full release compressed and outside the checkout.

## Prepare the environment

Use Linux x86-64 with CPython 3.12.14, the same pinned packages used for selection and an executable temporary directory. Run from the repository root. Keep the earlier setup's `$work` and `$py`. The tests use synthetic data. The selection check reads the manifest and code only.

```sh
r=benchmarks/regions
"$py" -m pip install markdown-it-py==4.0.0 mdurl==0.1.2
cmp "$work/regions.json" "$r/manifest.json"
"$py" -I -B "$r/test.py"
"$py" -I -B "$r/test_experiment.py" --markdown
"$py" -I -B "$r/experiment.py" --select
```

## Record the readers

Get the two official archives and checksum lists from trusted releases. The runner checks the archives against the lists, verifies the executable versions and records the exact bytes by digest. Checksums rely on the authenticity of the download source.

```sh
for v in 0.32.0 0.33.0; do
  base="https://github.com/mstuart/blood-spider/releases/download/v$v"
  mkdir -p "$work/$v"
  for asset in SHA256SUMS.txt "blood-spider-$v-linux-x86_64.tar.gz"; do
    curl -fsSL "$base/$asset" -o "$work/$v/$asset"
  done
done
"$py" -I -B "$r/experiment.py" --freeze --releases "$work"
```

Run `--freeze` only once. Publish the resulting `freeze.json`, manifest, protocol, runner and tests before extraction. For a published freeze skip creation and verify the existing file instead.

```sh
python3 -I -B "$r/experiment.py" --check-freeze
```

## Measure once

Run offline. The runner checks the committed freeze against Git HEAD and checks the uncompressed JSONL digest before parsing. It recreates the blinded HTML and verifies each input and reference commitment before that page reaches any reader. It reuses a single temporary input path and holds page counts and digests in memory. No page text appears in the report.

Each Spider command starts a fresh process. Trafilatura loads once in the parent. Each page receives a fresh fork with a temporary output file, so a large prediction cannot block on pipe capacity. The parent reaps a timed-out child before continuing. The accuracy protocol excludes the shared import from the 30-second call limit. It makes no speed claim.

```sh
"$py" -I -B "$r/experiment.py" --measure "$work/results.json" \
  --full "$work/regions.jsonl.gz" --releases "$work"
```

The runner creates a new report and prints aggregate scores after all readers finish. Disclose interruptions and publish the first complete report even if the primary difference is negative. The exact same input order applies to every replay.

## Check the report

Use `--verify` to validate counts, membership, statuses, saved hashes and summaries with the standard library. This checks internal consistency. Use `--replay` with the pinned environment and external files to recompute the actual predictions and compare every output digest.

```sh
python3 -I -B "$r/experiment.py" --verify "$work/results.json"
"$py" -I -B "$r/experiment.py" --replay "$work/results.json" \
  --full "$work/regions.jsonl.gz" --releases "$work"
```

Each reader row records token count, overlapping words, overlapping four-token sequences, status and the SHA-256 of the UTF-8 Markdown prediction. Blank and failed calls have zero counts and the digest of empty bytes. A nonblank Markdown string can render to zero tokens. The report includes a separate zero-token count.
