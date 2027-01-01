# Article quality on previously reviewed pages

The Spider 0.6.0 reader was tuned using both public corpora. These results compare behavior on known pages. They cannot estimate how well either reader will perform on unfamiliar sites.

## Full-corpus results

We ran Spider 0.6.0 and Trafilatura 2.4.0 on the same UTF-8 inputs. The 0.5.0 rows use the published post-review [article](../articles/reviewed.json) and [snippet](../snippets/reviewed.json) measurements. The Go and JavaScript rows come from the [archived Readability runs](../snippets/readers/). Both fresh Trafilatura runs matched the earlier counts and complete output hashes.

### Scrapinghub article bodies

| Reader | F1 | Precision | Recall | Exact matches | Empty |
| --- | ---: | ---: | ---: | ---: | ---: |
| Spider 0.6.0 | 0.9787 | 0.9707 | 0.9870 | 64 | 0 |
| Trafilatura 2.4.0 | 0.9597 | 0.9419 | 0.9782 | 53 | 0 |
| Spider 0.5.0, archived | 0.9777 | 0.9674 | 0.9882 | 69 | 0 |

All three readers returned text for all 181 pages. Compared with 0.5.0, Spider 0.6.0 improved precision but lost some recall and five exact matches. The interval for the F1 difference includes zero.

### Multilingual snippets

| Reader | F1 | Precision | Recall | Missed | Extra | Empty |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Spider 0.6.0 | 0.9331 | 0.9122 | 0.9550 | 134 | 274 | 6 |
| Trafilatura 2.4.0 | 0.9230 | 0.8910 | 0.9574 | 127 | 349 | 0 |
| Spider 0.5.0, archived | 0.9167 | 0.8928 | 0.9419 | 173 | 337 | 18 |
| Readeck Go Readability 2.1.3, archived | 0.8971 | 0.8561 | 0.9423 | 172 | 472 | 2 |
| Mozilla Readability 0.6.0, archived | 0.8955 | 0.8557 | 0.9392 | 181 | 472 | 2 |

Spider 0.6.0 kept 75 fewer unwanted snippets than Trafilatura and missed seven more required snippets. Spider abstained on five pages and hit `ExtractError.Limit` on one (zero-based index 267). All six pages contribute to the scores.

### Paired F1 differences

Positive values favor Spider 0.6.0. We resampled pages with replacement 10,000 times per corpus using seed 500. Each draw uses the same page indices for both readers and recomputes both F1 scores. The intervals give the 2.5th and 97.5th percentiles of those differences.

| Corpus | Comparator | Difference | 95% paired interval |
| --- | --- | ---: | ---: |
| Articles | Trafilatura 2.4.0 | +0.0190 | +0.0105 to +0.0288 |
| Articles | Spider 0.5.0 | +0.0011 | −0.0004 to +0.0030 |
| Snippets | Trafilatura 2.4.0 | +0.0101 | +0.0011 to +0.0192 |
| Snippets | Spider 0.5.0 | +0.0164 | +0.0125 to +0.0206 |

These intervals describe variation within the reviewed sample. They assume independent pages and cannot account for tuning or shared site templates. German contributes 689 of the 1,018 multilingual pages. Trafilatura also uses that collection for regression testing.

## What the scores measure

[Scrapinghub](https://github.com/scrapinghub/article-extraction-benchmark/tree/4a3bc979f76c0df73cb95fe272e2fc1b96f9f010) provides 181 saved pages and full reference articles. We use [the same scoring rules as 0.5.0](../articles/README.md#scoring). Each overlapping four-token sequence counts once per occurrence. A shorter nonempty text contributes one sequence. The scorer preserves case and finds Unicode word tokens with `\w+`. It averages precision and recall across pages separately, then computes their harmonic mean. Pages with no predicted tokens contribute no precision. Pages with no reference tokens contribute no recall. Accuracy measures exact token matches.

[Trafilatura's multilingual benchmark](https://github.com/adbar/trafilatura/tree/e61339457c096b7efb090dc22ea6fd543a73b4e6/tests) checks 2,979 passages to include and 2,810 to exclude across 1,018 pages. Each label counts once per page after filtering control characters, applying Unicode NFC and collapsing whitespace. The scorer matches case-sensitive substrings and pools counts across all pages. Accuracy credits included positives and excluded negatives. The [snippet comparison](../snippets/) explains the limits of these checks. In particular, an unwanted paragraph without a corresponding label carries no penalty.

The two F1 scores use different units and averaging rules. Compare readers within each corpus. Both tasks measure saved article text and omit fetching, rendering, metadata, and throughput.

## Check the saved results offline

From the repository root, use Python 3.12 with the standard library.

```sh
python3 -I -B benchmarks/quality/run.py --verify
```

The [report](results.json) contains `articles` and `snippets` sections. Each section's `ids` gives the page order for `input_sha256` and each live reader's `rows`, `status`, and `digests`. Article IDs come from the corpus. Snippet IDs are SHA-256 hashes of the URLs in sorted URL order. The report stores counts and hashes without reproducing page content.

- Article rows contain matched, extra, and missing word sequences, followed by a flag for exact token equality.
- Snippet rows contain true positives, false positives, false negatives, and true negatives.
- `digests` covers raw UTF-8 output per page. The aggregate `output_sha256` prefixes each page's output with its byte length as an eight-byte big-endian integer before hashing the concatenation.
- `comparison.previous` uses the reviewed 0.5.0 counts. `comparison.trafilatura` uses the new Trafilatura run.

The verifier checks input manifests, archive fingerprints, reference totals, status consistency, and the integrity of the saved count and digest arrays. It recomputes the reader scores and paired intervals. To check the extracted text against the recorded hashes, rerun the readers.

## Rerun both readers

Use the Spider 0.6.0 executable at `./spider`, Git, and Python 3.12. The following commands download the two pinned Git revisions and the Python dependencies. The [runner](run.py) reads Git blobs directly and uses the installed Trafilatura package for extraction.

```sh
work=$(mktemp -d)
git init -q "$work/articles"
git -C "$work/articles" fetch --depth 1 https://github.com/scrapinghub/article-extraction-benchmark.git 4a3bc979f76c0df73cb95fe272e2fc1b96f9f010
git init -q "$work/snippets"
git -C "$work/snippets" fetch --depth 1 https://github.com/adbar/trafilatura.git e61339457c096b7efb090dc22ea6fd543a73b4e6
python3.12 -m venv "$work/env"
py="$work/env/bin/python"
"$py" -m pip install -r benchmarks/articles/requirements.txt
"$py" -I -B benchmarks/quality/run.py \
  --articles "$work/articles" --snippets "$work/snippets" \
  --spider ./spider --output "$work/results.json"
python3 -I -B benchmarks/quality/run.py --verify --input "$work/results.json"
```

Spider runs `article input.html --text` in a fresh process for each page with a 30-second timeout. Trafilatura 2.4.0 runs in one interpreter with comments disabled. On the multilingual task the runner explicitly enables fallback and tables and disables formatting. Both readers receive the same HTML. Scrapinghub's inputs decoded as UTF-8 without repairs. Trafilatura's decoder transcoded 28 multilingual pages to UTF-8 for both readers.

Exit code 1 with no Spider output or a Trafilatura result of `None` counts as an abstention. Other failed exits, a timeout, invalid UTF-8 output, or an extraction exception count as errors. Both abstentions and errors enter scoring as empty predictions. The runner retains successful empty outputs separately in `status`.

Use `cmp benchmarks/quality/results.json "$work/results.json"` to compare the entire report on the same Python version and executable. Binary hashes can differ across builds and platforms. To check reader behavior across builds, compare the output fingerprints, counts, and statuses.

```sh
python3 - "$work/results.json" <<'PY'
import json
import sys
from pathlib import Path

saved, rerun = [json.loads(Path(p).read_bytes()) for p in ("benchmarks/quality/results.json", sys.argv[1])]
for task in ("articles", "snippets"):
    for reader in ("article", "trafilatura_live"):
        for key in ("rows", "status", "digests", "output_sha256"):
            if saved[task]["live"][reader][key] != rerun[task]["live"][reader][key]:
                raise SystemExit(f"Mismatch in {task} {reader} {key}")
print("All page counts, statuses and output hashes match")
PY
```

## Measure extraction speed

From the repository root, use the same interpreter, executable and article corpus as the quality run. Replace `/data/articles` with the checkout path.

```sh
python benchmarks/articles/throughput.py /data/articles --current --spider ./spider --quality benchmarks/quality/results.json --output /tmp/reader-times.json
python3 benchmarks/articles/throughput.py --current --verify
```

To time your own build, point `--quality` at its paired results. The second command verifies the committed timing archive offline. After one warm-up, six randomized passes alternate which reader runs first. The median time to read all 181 saved articles was 731.7 ms for Spider and 4,083.4 ms for Trafilatura. Spider starts a fresh process per file. Python imports Trafilatura once. The harness checks output digests and exit statuses on every pass. The run excludes network and browser work.

## Repeat the timing with Spider 0.9

Spider 0.9 reproduced the same text and status on all 1,333 pages across three corpora. On a separate [timing run](throughput-0.9.0.json), the median for the 181 articles was 486.546 ms for Spider 0.9 and 3,649.212 ms for Trafilatura 2.4. That is 372.0 and 49.6 pages/s on this shared Linux host. Machine load differed between runs. Comparing these times with the earlier 0.6 run cannot isolate a version effect.

Check the [recorded replay](replay-0.9.0.json), build identities and all output digests offline.

```sh
python3 -I -B benchmarks/time_reader.py --verify
```

To time a new local build, follow the input instructions above and the [Readability guide](../readability/). Use the same interpreter for both commands. The first command checks every output and status against the [current snapshot](../reader_examples/release.json). To check the earlier reader, append `--snapshot 0.70` to the replay command before the redirect. The timer checks the executable hash, then requires the scored text and failures on every pass.

```sh
python -I -B benchmarks/replay_reader.py --spider ./spider \
  --articles /data/articles --snippets /data/snippets --readability /data/test-pages > replay-local.json
python -I -B benchmarks/time_reader.py /data/articles --spider ./spider \
  --replay replay-local.json --output timing-local.json
```
