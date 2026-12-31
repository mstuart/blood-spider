# Compare native readers during development

Use [followup.py](followup.py) to check a local Spider executable on the same 191 pages from 97 sites as the [first comparison](results.json). Treat these pages as **development data**. The [original protocol](PROTOCOL.md) covered main Markdown extraction. This follow-up adds article text after the first results were known.

## Which command should I use?

For a plain news article, start with `spider article INPUT --text`. For a regular saved file between 2 and 4 MiB, add `--large-file`. Choose `spider markdown INPUT --main` if you need the page’s links, tables or headings. The supplied references contain article text, so extra page structure can lower the score.

| Reader | Word F1 by site | Four-word F1 by site | Pages with text |
| --- | ---: | ---: | ---: |
| [Spider 0.37 article](v037.json) | 0.9059 | 0.8984 | 187 of 191 |
| [Spider 0.38 article](v038.json) | 0.9059 | 0.8984 | 187 of 191 |
| Spider 0.37 and 0.38 main Markdown | 0.8011 | 0.7892 | 191 of 191 |
| [Trafilatura 2.4 Markdown](results.json) | 0.9233 | 0.9128 | 191 of 191 |

Spider’s article reader returned three empty results and rejected one file over the default size limit. All four pages count toward the averages. The Markdown commands used the larger file limit.

The article comparison followed the [first Markdown results](RESULTS.md). Treat it as an exploratory comparison across two output formats. The site-averaged word F1 difference for Spider 0.37 article minus Trafilatura Markdown was −0.0174. Its paired 95% interval ran from −0.0427 to +0.0077. Both Spider commands reproduced every status, overlap count and output hash in 0.38. Changes on other sites did not close this gap.

## Measure both commands

Start at the repository root with the [publisher archive and Python environment](README.md#reproduce-the-selection). Keep `$work` outside Git. Set `$baseline` to the official Spider 0.37.0 Linux x86-64 executable and `$candidate` to the executable you want to test. The frozen 0.37.0 binary digest is under `sha256.candidate.binary` in [freeze.json](freeze.json). Check the baseline against that digest before calling it the official release.

Run offline. Each measurement creates a new report and refuses to overwrite a file.

```sh
r=benchmarks/publishers
archive="$work/news.tar.gz"
python3 -I -B -S "$r/test_followup.py"
"$py" -I -B "$r/followup.py" --measure "$work/baseline.json" \
  --source "$archive" --binary "$baseline"
"$py" -I -B "$r/followup.py" --measure "$work/candidate.json" \
  --source "$archive" --binary "$candidate"
```

The runner checks the frozen files, published results, source inventory, HTML and reference digests. For each page it runs two fresh processes with 30 seconds each.

| Command | Text scored |
| --- | --- |
| `spider article INPUT --text` | Raw UTF-8 stdout |
| `spider markdown INPUT --main --large-file` | Text from the original [Markdown projection](../webmain/run.py) |

The article command uses the default saved-file limit of 2 MiB in Spider 0.37.0. A file size rejection counts as `size`. The runner keeps that page and gives it zero credit without retrying. Empty output, errors, timeouts, Markdown projection failures and predictions with zero tokens also score zero. Each row records predicted token count, word hits, contiguous four-token hits, status and SHA-256 of raw stdout, including partial output on failure. Keep source files and reader text outside Git.

## Compare with an earlier run

Use the same runner revision for both reports. Verification uses the Python standard library and the checked-in files. It checks membership, order, counts, statuses and commitments, then recomputes all scores and intervals.

```sh
python3 -I -B -S "$r/followup.py" --verify "$work/candidate.json" \
  --against "$work/baseline.json"
```

Both modes compare against the published **Markdown** rows for Spider 0.37.0 and Trafilatura 2.4.0. The optional `--against` adds `candidate_minus_earlier` to the printed summary for each mode, comparing article with article and Markdown with Markdown. A positive difference favors the candidate. The report file stays unchanged.

Read `site_f1` for word F1 and `site_four` for four-token F1. Each site has equal weight. Paired differences use the [original site bootstrap](PROTOCOL.md#record-and-compare-the-readers). The `better`, `worse` and `tied` counts refer to pages. Intervals describe this sample and cannot account for tuning on it.

## Replay native outputs

Use the exact executable recorded in the report. Replay verifies the report, checks the retained HTML against the manifest, and reruns both commands. It compares each native status and stdout digest without installing Markdown dependencies.

```sh
python3 -I -B -S "$r/followup.py" --replay "$work/candidate.json" \
  --source "$archive" --binary "$candidate"
```

To check the reference text, Markdown rendering and token counts from scratch, repeat `--measure` with a new filename, then use `cmp` on the two reports.
