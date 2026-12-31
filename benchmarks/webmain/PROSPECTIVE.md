# Prospective comparison on 212 WebMainBench pages

Use the entire [reserved split](README.md) once, after the releases and the protocol are fixed. The primary comparison is the page-mean difference in word F1 between Spider 0.26.0 main-content Markdown and Trafilatura 2.4.0 Markdown. Report the same difference against Spider 0.25.0. The secondary comparison uses Spider article text and Trafilatura plain text. Report both comparisons whatever the direction. Do not tune the readers, adjust thresholds, switch modes, exclude failures or change the split in response to these results.

## Freeze before scoring

The [selection manifest](manifest.json) assigned 212 pages from 147 sites to the reserve, disjoint from 176 development pages on 158 sites. The selection excluded 157 other pages. The [metadata check](prospective.py) validates the original manifest, split rule, site separation and reserved ID, site, HTML and reference commitments. Neither that check nor freezing reads the corpus. This split tests generalization to different sites in the same dataset. It does not establish that other readers have never seen these pages.

Run from the repository root after both Linux x86-64 releases and their checksums are available. Use Python 3.12 and an executable temporary directory. Use the same Python environment for measurement and replay.

```sh
work=$(mktemp -d)
python3.12 -m venv "$work/venv"
py="$work/venv/bin/python"
"$py" -m pip install -r benchmarks/articles/requirements.txt markdown-it-py==4.0.0 mdurl==0.1.2
"$py" -I -B benchmarks/webmain/test.py --markdown
"$py" -I -B benchmarks/webmain/test_prospective.py
"$py" -I -B benchmarks/webmain/prospective.py --select
for v in 0.25.0 0.26.0; do
  mkdir -p "$work/$v"
  base="https://github.com/mstuart/blood-spider/releases/download/v$v"
  for asset in SHA256SUMS.txt "blood-spider-$v-linux-x86_64.tar.gz"; do
    curl -fsSL "$base/$asset" -o "$work/$v/$asset"
  done
done
"$py" -I -B benchmarks/webmain/prospective.py --freeze --releases "$work"
python3 -I -B benchmarks/webmain/prospective.py --check-freeze
```

Use the official release files. The runner checks the archive against the accompanying checksum list, reads its single regular `spider` member, checks the ELF architecture and runs `--version`. It writes `prospective-freeze.json` once. This file records the release archive, checksum list and executable hashes, Python package versions, CLI flags, sample commitment, bootstrap settings and source hashes for both the new protocol and the earlier measurement, including the [development modes](development.py). The checksums identify downloaded bytes. Obtain them from a trusted release.

Commit the protocol, runner, synthetic tests and freeze together and publish the commit before the first measurement. The runner rejects an uncommitted freeze. Record any interrupted attempts. Keep and publish the first completed run. After that run these pages are development data.

## Run once

Fetch the pinned [WebMainBench Markdown subset](README.md) outside the repository. Keep the HTML and references private to the experiment. Run the measurement without network access. Each input is a saved local file. The runner never executes page scripts or supplies the original URL to a reader.

```sh
curl -fsSL https://huggingface.co/datasets/opendatalab/WebMainBench/resolve/5da0972e9b58d0c7891ae75053ced97c268f52e3/WebMainBench_545.jsonl -o "$work/webmain.jsonl"
report="$work/prospective-results.json"
"$py" -I -B benchmarks/webmain/prospective.py --measure "$report" --releases "$work" --corpus "$work/webmain.jsonl"
python3 -I -B benchmarks/webmain/prospective.py --verify "$report"
```

The runner checks the frozen identities before opening the source file. It checks the complete corpus SHA-256, all 545 ID digests, and the HTML and Markdown digests for every selected page before the first reader call. It processes the 212 page IDs in sorted digest order. If the corpus, environment, reference conversion or freeze fails validation, stop and report the interruption. Keep a new output path for each attempt. Individual reader errors remain in the results.

For each page, run Markdown first, then plain text. Within each format use Spider 0.26.0, Spider 0.25.0, then Trafilatura 2.4.0.

| Format | Both Spider releases | Trafilatura |
| --- | --- | --- |
| Markdown | `spider markdown FILE --main --large-file` | `extract(html, output_format="markdown", include_comments=False)` |
| Plain text | `spider article FILE --text --large-file` | `extract(html, output_format="txt", include_comments=False)` |

Start each Spider command in a fresh process with a 30-second limit. Trafilatura runs in process without a timer, as in the [earlier protocol](MEASUREMENT.md). Do not compare elapsed time. Blank output, including a Spider exit of 1 with blank stdout, counts as `empty`. Other nonzero exits, decoding failures and reader or prediction conversion exceptions count as `error`. Expired commands count as `timeout`. All three statuses receive zero on both metrics. Nonblank predictions with no rendered tokens retain status `ok` and also score zero.

## Score and report

Reuse the [original scorer](run.py). Render references and Markdown predictions with markdown-it-py 4.0.0 in CommonMark mode with tables. Parse fragments in lxml with network access disabled. Remove script, style, template and noscript elements. Join text nodes with spaces. Use plain text directly. Normalize to NFKC and case-fold. Retain repeated words, counting Han characters individually in the scorer's specified ranges.

For each page divide twice the multiset overlap by the sum of predicted and reference token counts. Score zero if the denominator is zero. Repeat for contiguous four-token sequences. Take the mean over all 212 pages with equal page weights. This custom metric measures text coverage. It cannot establish Markdown structure, table geometry, code fidelity or an official leaderboard score.

Report status counts and zero-token predictions separately for each reader, then mean word and four-token F1. For each format compare the candidate to each other reader. Report transitions from comparator status to candidate status and counts of better, worse and tied word F1. Compute candidate minus comparator on every page. As in the earlier comparison, draw 147 sites with replacement 10,000 times with seed 230545. Include every page each time its site appears. Report sorted page-weighted differences at positions 250 and 9,750 counting from one. These intervals describe individual paired differences without adjustment for multiple comparisons.

The report stores reference token counts and one array per reader and page. The array contains predicted tokens, overlapping tokens, overlapping four-token sequences, status and the SHA-256 of the original prediction including whitespace. Empty and failed predictions use the digest of the empty string. The report also identifies the exact freeze by SHA-256. Offline verification checks membership, order, count bounds, status consistency and recomputed summaries. To compare all saved statuses, counts and prediction hashes against the frozen readers after publication, run the following command.

```sh
"$py" -I -B benchmarks/webmain/prospective.py --replay "$report" --releases "$work" --corpus "$work/webmain.jsonl"
```
