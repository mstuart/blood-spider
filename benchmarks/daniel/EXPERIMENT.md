# First DAnIEL comparison

Follow the [selection rules](SELECTION.md) and [proposal](PROPOSAL.md) for all 1,171 pages on 385 sites from the [pinned DAnIEL snapshot](README.md). The primary result is the mean across sites of Spider 0.28.0's advantage in word F1 over Trafilatura 2.4.0. Report the signed difference and interval even if negative. The comparison with Spider 0.27.0 is secondary.

The sample covers news saved in 2011–2012. We screened for overlap with earlier Spider comparisons and for malformed or unsupported references. Other readers or their developers may have used this public material before. This design cannot establish the completeness of each reference, measure current web layouts or reproduce an official leaderboard.

## Before scoring

Reproduce the full [selection audit](README.md#reproduce-the-audit) and check the manifest byte for byte. Do not inspect individual cases, pilot reader settings, tune on these pages or drop any selected page. Keep the original archive outside the checkout.

Run from the repository root. Use CPython 3.12.14 on Linux x86-64 and an executable temporary directory. Install the [pinned dependencies](../articles/requirements.txt) in a clean environment. The synthetic tests, metadata check, freeze check and report verification use only the standard library. No reader sees an input during these steps.

```sh
work=$(mktemp -d)
python3.12 -m venv "$work/venv"
py="$work/venv/bin/python"
"$py" -m pip install -r benchmarks/articles/requirements.txt
runner=benchmarks/daniel/experiment.py
"$py" -I -B benchmarks/daniel/test.py
"$py" -I -B benchmarks/daniel/test_experiment.py
"$py" -I -B "$runner" --select
```

Once both releases are available, obtain each official archive and its checksum list from the trusted release. Checksums establish byte identity. Their authenticity depends on the source.

```sh
for v in 0.27.0 0.28.0; do
  mkdir -p "$work/$v"
  base="https://github.com/mstuart/blood-spider/releases/download/v$v"
  for asset in SHA256SUMS.txt "blood-spider-$v-linux-x86_64.tar.gz"; do
    curl -fsSL "$base/$asset" -o "$work/$v/$asset"
  done
done
"$py" -I -B "$runner" --freeze --releases "$work"
"$py" -I -B "$runner" --check-freeze
```

The [runner](experiment.py) verifies the release checksum, ELF target and CLI version. The freeze records the archive, executable and checksum list hashes. It also locks the Python patch version, package versions, earlier [tokenizer and scorer](../webmain/run.py), selection code, protocol, tests and sample commitment. It writes `benchmarks/daniel/freeze.json` once and never opens the corpus during freezing.

Commit and publish the protocol, runner, tests and freeze together before the first measurement. The runner checks the local commit against the frozen files. Record any interruption, keep a fresh path for every attempt and publish the first completed run. These pages become development data after that run.

## Measure once

Set `archive` to the external [Waddle archive](README.md#reproduce-the-audit) from the audit. Disable network access during measurement and replay. Use the same environment for both.

```sh
report="$work/results.json"
"$py" -I -B "$runner" --measure "$report" --releases "$work" --archive "$archive"
"$py" -I -B "$runner" --verify "$report"
```

Before any extraction, verify the frozen readers, corpus tree, all page IDs, selected HTML and reference hashes, language tags and reference token counts. Stop on any drift. Process pages by ascending ID digest. For each page run the following readers in order, with the same local UTF-8 input and no URL, renderer or page-specific options.

1. Spider 0.28.0 runs `spider article FILE --text --large-file`.
2. Spider 0.27.0 runs the same command.
3. Trafilatura 2.4.0 runs `extract(html, output_format="txt", include_comments=False)`.

Use a fresh process with a 30-second timeout for each call, including Python imports. Do not compare elapsed time. Record blank output and a Spider exit of 1 with blank stdout as `empty`. Other nonzero exits, launch failures and decoding failures are `error`. Timeouts are `timeout`. These statuses all score zero. A nonblank prediction with no tokens retains status `ok` and scores zero. Keep every failed call in the denominator and never retry individual failures.

## Score and verify

Decode the paragraph references exactly as in the selection audit. Normalize both texts to Unicode NFKC, case-fold and count words, splitting Han characters individually in the scorer's specified ranges. Keep repetitions. For each page, divide twice the multiset overlap by the sum of predicted and reference token counts. A zero denominator scores zero. Repeat for consecutive four-token sequences.

For each comparison, subtract the comparator's word F1 from the candidate's on every page. Average differences within sites, then weight the site means equally. Draw 385 site means with replacement from the list ordered by ascending site digest. Use Python's `random.Random(3201).choices` for 10,000 draws of this size, restarting the seed for each comparison. Report the 250th and 9,750th sorted bootstrap means, counting from one.

Also report equally weighted page means, wins, ties, losses, status transitions, reader status counts and zero-token counts. Report page and site means for both metrics and descriptive page means and counts by language. A few prolific publishers contribute much of the sample in some languages. Avoid inferring broad language performance from those groups.

Each report row contains one array per reader with predicted token count, matching tokens, matching four-token sequences, status and SHA-256 of the original prediction including whitespace. Failed and blank predictions use the empty string digest. The manifest supplies reference counts. Offline verification checks the freeze digest, page and reader order, count bounds, statuses and recomputed summaries. To verify individual output hashes, replay after publication.

```sh
"$py" -I -B "$runner" --replay "$report" --releases "$work" --archive "$archive"
```
