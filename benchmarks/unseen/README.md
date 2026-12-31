# Article extraction on held-out domains

For a later regression check, [replay the 23 remaining empty pages with Spider 0.22](body.md). The table below records the original results before those pages were used for development.

On 292 pages from 47 held-out domains, Spider 0.13.0 and 0.12.0 returned identical text and statuses. Both had higher precision than Trafilatura 2.4.0 but lower recall and F1. **Spider abstained on 33 pages**, all from three domains. Trafilatura returned text for every page. No reader reported an execution error. The [abstention analysis](diagnostics.md) compares those three domains and tests layout markers separately.

| Reader | F1 | Precision | Recall | Exact pages | Empty pages |
| --- | ---: | ---: | ---: | ---: | ---: |
| Spider 0.13.0 | 0.8829 | 0.9234 | 0.8458 | 47 | 33 |
| Spider 0.12.0 | 0.8829 | 0.9234 | 0.8458 | 47 | 33 |
| Trafilatura 2.4.0 | 0.9239 | 0.8882 | 0.9626 | 29 | 0 |

The [held-out F1 difference](holdout.json) for Spider 0.13.0 minus Trafilatura was −0.0410. The 95% paired bootstrap interval was −0.1138 to +0.0149. It includes zero, so the sample leaves the ranking on other domains uncertain. Each of 10,000 draws samples 47 domains with replacement using seed 1300. Both readers get the same domains, including every page on each sampled domain. The bounds are the 2.5th and 97.5th percentiles of the recomputed F1 differences.

## What changed during development

We reviewed 200 pages on 33 separate domains. Two photo stories lost most of their text because Spider discarded captions. The revised reader keeps captions when the page, main region, or article identifies itself as a gallery, slideshow, or photo essay. It also filters inline prompts and interactive FAQ widgets. These changes improved page F1 on 12 development pages. The other 188 outputs stayed the same.

| Reader | Development F1 | Precision | Recall | Exact pages | Empty pages |
| --- | ---: | ---: | ---: | ---: | ---: |
| Spider 0.13.0 | 0.9520 | 0.9540 | 0.9499 | 28 | 0 |
| Spider 0.12.0 | 0.9460 | 0.9513 | 0.9407 | 28 | 0 |
| Trafilatura 2.4.0 | 0.9392 | 0.9331 | 0.9453 | 13 | 0 |

We froze the [development build](dev.json) before running any reader on the held-out pages. Its SHA-256 was `24d5783dd6246b88497c5af7f11b2338e3cb2b74e3fa1910c5d0d1d69d21aa15`. The development gain did not carry over to the held-out domains.

## How we selected the pages

The [Dragnet data project](https://github.com/dragnet-org/dragnet_data/tree/5d97da4c3c5cf775fa02794b84d31786b8d51d3a) provides 500 saved pages with manually selected body text under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Its [annotation rules](https://github.com/dragnet-org/dragnet_data/blob/5d97da4c3c5cf775fa02794b84d31786b8d51d3a/README.md#gold-standard-metadata-extractions) include subtitles and visible captions, with exceptions for photo galleries and source credits. The comparison measures agreement with those labels. It excludes metadata, rendering, fetching, and speed.

The [overlap audit](prepare.py) checked all pages against the 181 [Scrapinghub articles](../articles/), 1,018 [Trafilatura snippet pages](../snippets/), and 134 [Readeck fixtures](../readability/). It found no prior matches. It excluded five empty references and three duplicates within Dragnet, keeping the first eligible UUID in sorted order.

- The audit compares input SHA-256 hashes and normalized URLs. It considers earlier source URLs, canonical links, and Open Graph URLs. It strips `www.`, ignores schemes, ports, queries, and fragments, and compares decoded, case-folded paths without trailing slashes.
- For overlap detection only, it normalizes text with Unicode NFKC and case folding. It checks for identical word sequences and searches for nonoverlapping 12-word phrases from each new reference at every offset in earlier page text and available full references. A match requires at least three distinct phrases covering at least half the distinct sampled phrases. It also checks later Dragnet references against retained ones.
- The development set uses every domain found in the earlier URLs. Because Readeck fixtures lack a uniform source URL, the audit also counts domains linked at least twice by any one of those fixtures. The remaining domains form the holdout. Subdomains stay together. The grouping uses the last two labels, or three under `.co.uk`, the only multi-label public suffix in these Dragnet URLs.

This selection can miss alternate domains, revised articles, or shared site templates. It can also move an unrelated linked domain into development. The split is specific to these earlier Spider tests. Other projects may have used the public dataset.

## How to interpret F1

We use the [Scrapinghub scoring convention](../articles/README.md#scoring). Each occurrence of four consecutive case-sensitive Unicode `\w+` tokens counts once. Shorter nonempty texts contribute one sequence. F1 is the harmonic mean of page-average precision and page-average recall. Empty predictions contribute zero recall and **drop out of the precision average**. Exact matches require identical token sequences.

Both Spider executables run `article FILE --text` in new processes with a 30-second timeout per page. Trafilatura runs in one Python interpreter with `extract(html, include_comments=False)`. Both interfaces receive the same UTF-8 HTML. Spider exit 1 with no text or Trafilatura returning `None` counts as an abstention. Other failed exits, timeouts, invalid output encoding, and extraction exceptions count as errors. Both abstentions and errors score as empty predictions.

## Verify the saved results offline

Run from the repository root with Python 3.12. These checks need only the standard library.

```sh
python3 -I -B benchmarks/unseen/run.py --verify
python3 -I -B benchmarks/unseen/run.py --verify --split holdout
```

The [manifest](manifest.json) maps UUIDs to a domain hash prefix, split, HTML hash, reference hash, and reference token count. Each reader's rows follow the manifest order for that split. They record matched, extra, and missing sequences, exact token equality, status, and output SHA-256. The verifier checks the saved files' hashes, domain separation, counts, scores, and intervals. Rerun extraction to check the actual text hashes.

## Replay the 492 pages with a newer Spider build

The [0.14 layout changes](diagnostics.md#replay-the-014-changes) recovered ten articles that Spider 0.13.0 skipped. This regression check uses all 200 development pages and 292 previously held-out pages. The 0.15 development candidate reproduced the 0.14 counts, statuses, and output hashes on all 492 pages.

Run the first command to verify the [archived changes](layouts.json) offline with Python 3.12. For the second, download just the two Dragnet archives using the first loop in [Run the readers](#run-the-readers). Keep `work` set to their directory and choose a trusted Spider executable. The replay needs no Python packages.

```sh
python3 -I -B benchmarks/unseen/layouts.py
python3 -I -B benchmarks/unseen/layouts.py --spider ./spider --dragnet "$work"
```

The verifier pins the 0.14 report and its executable hash. A replay can use another version. It prints the tested executable's version and SHA-256, and fails on any changed row or score. Add `--output "$work/replay.json"` to save a successful comparison to a new file.

## Run the readers

Use Python 3.12, curl, Spider 0.13.0 at `./spider`, and the [0.12.0 executable](https://github.com/mstuart/blood-spider/releases/tag/v0.12.0) at `./spider-0.12.0`. These commands download the pinned archives and Python dependencies. The runner checks both archives against the upstream Git LFS hashes before reading entries in memory.

```sh
work=$(mktemp -d)
rev=5d97da4c3c5cf775fa02794b84d31786b8d51d3a
for name in html meta; do
  curl -fLsS "https://media.githubusercontent.com/media/dragnet-org/dragnet_data/$rev/data/$name.tar.gz" \
    -o "$work/$name.tar.gz"
done
python3.12 -m venv "$work/env"
py="$work/env/bin/python"
"$py" -m pip install -r benchmarks/articles/requirements.txt
for split in dev holdout; do
  "$py" -I -B benchmarks/unseen/run.py --dragnet "$work" --split "$split" \
    --spider ./spider --baseline ./spider-0.12.0 --output "$work/$split.json"
  python3 -I -B benchmarks/unseen/run.py --verify --split "$split" --output "$work/$split.json"
done
```

Executable hashes can differ between builds. Compare the page counts, statuses, and output hashes for every reader.

```sh
python3 - "$work" <<'PY'
import json
import sys
from pathlib import Path

for split in ("dev", "holdout"):
    saved, local = [json.loads((Path(root) / (split + ".json")).read_bytes())
                    for root in ("benchmarks/unseen", sys.argv[1])]
    for key, reader in saved["readers"].items():
        if reader["rows"] != local["readers"][key]["rows"]:
            raise SystemExit(f"Mismatch in {split} for {key}")
print("All rows match")
PY
```

## Repeat the overlap audit

Use Git and Go 1.23 or newer. Keep `work` and `py` from the previous step. This downloads the three earlier corpora and compares the computed split with the saved manifest.

```sh
git init -q "$work/articles"
git -C "$work/articles" fetch --depth 1 https://github.com/scrapinghub/article-extraction-benchmark.git 4a3bc979f76c0df73cb95fe272e2fc1b96f9f010
git init -q "$work/snippets"
git -C "$work/snippets" fetch --depth 1 https://github.com/adbar/trafilatura.git e61339457c096b7efb090dc22ea6fd543a73b4e6
module=codeberg.org/readeck/go-readability/v2@v2.1.3
go mod download "$module"
"$py" -I -B benchmarks/unseen/prepare.py --dragnet "$work" --articles "$work/articles" \
  --snippets "$work/snippets" --readability "$(go env GOMODCACHE)/$module/test-pages"
```
