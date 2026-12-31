# Check the Russian news comparison

Use the Python 3.12 standard library to check a published report. You can reproduce the scores and paired intervals from counts without downloading any pages or running a reader. Start at the repository root.

```sh
r=benchmarks/ispras
python3 -I -B -S "$r/test_compare.py"
python3 -I -B -S "$r/compare.py" --select
python3 -I -B -S "$r/compare.py" --check-freeze
python3 -I -B -S "$r/compare.py" --verify "$r/results.json"
```

The tests use synthetic inputs. The verifier checks the [protocol](PROTOCOL.md), [clarifications](CLARIFICATIONS.md), selection, evaluator files, reader order, statuses, counts, and report digests for consistency. It prints the recomputed summary. To check the predictions themselves, replay the comparison.

## Replay the readers offline

Use a Git checkout with an executable temporary directory on Linux x86-64. Set `py` to the CPython 3.12.14 executable in the [pinned environment](../regions/EXPERIMENT.md#prepare-the-environment). Set `work` to a directory outside the checkout. Keep the original `russian.json` there. For each official Spider release, put `SHA256SUMS.txt` and `blood-spider-VERSION-linux-x86_64.tar.gz` in `$work/VERSION`, replacing `VERSION` with `0.39.0` or `0.38.0`.

```sh
"$py" -I -B "$r/compare.py" --replay "$r/results.json" \
  --source "$work/russian.json" --releases "$work"
```

Replay checks the archive checksums, executable hashes, CLI versions, and package versions. It checks the source digest and verifies each retained input and reference before running all five readers. Each Spider call gets a fresh process. Each Trafilatura call gets a fresh child after import. The 30-second limit applies to each call. A match requires the same counts, statuses, and output hashes in source order.

## Record the first run

Skip this step for an existing freeze. After publishing the selection, run `"$py" -I -B "$r/compare.py" --freeze --releases "$work"` once using trusted release files. Commit and publish `freeze.json` and every listed file before measurement. The runner checks these files against Git HEAD.

To measure offline, replace `--replay "$r/results.json"` in the replay command with `--measure "$work/results.json"`. Choose a new output file. Publish the first complete report before investigating errors. Record any interruptions and deviations.

## Read the counts

Each reader row contains the output token count, matching words, matching four-word sequences, status, and SHA-256 of the UTF-8 output before Markdown projection. Empty results, errors, timeouts, and size rejections have zero counts and the digest of empty bytes. A nonblank result can yield zero tokens. Files over 4 MiB stay in the comparison.

The primary estimate is `summary.paired.candidate_text_minus_trafilatura_text.site_difference`. It gives each site equal weight. The bootstrap sorts the site means of the paired differences in ascending numerical order before sampling. The `better`, `worse`, and `tied` fields count pages for the first reader against the second. The nested `sites` fields count sites. The `four` fields repeat the comparison for four-word sequences. All secondary comparisons are exploratory.
