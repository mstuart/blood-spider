# Article text on Readability fixtures

Spider 0.6.0 had the highest precision on 134 saved pages. Trafilatura returned text on every page and had the highest recall. Both paired intervals for the F1 differences include zero, so these results leave the F1 ranking uncertain.

| Reader | F1 | Precision | Recall | Exact pages | Empty pages |
| --- | ---: | ---: | ---: | ---: | ---: |
| Spider 0.6.0 | 0.9393 | 0.9733 | 0.9076 | 21 | 4 |
| Spider 0.5.0 | 0.9345 | 0.9683 | 0.9030 | 22 | 4 |
| Trafilatura 2.4.0 | 0.9329 | 0.9448 | 0.9213 | 30 | 0 |

Each Spider version abstained four times. No reader had an execution error. All 134 references contained text. Every source file contained valid UTF-8.

| Spider 0.6.0 minus comparator | F1 difference | 95% paired bootstrap interval |
| --- | ---: | ---: |
| Spider 0.5.0 | +0.0048 | −0.0013 to +0.0155 |
| Trafilatura 2.4.0 | +0.0064 | −0.0150 to +0.0282 |

We froze the Spider 0.6.0 reader before opening the fixture pairs or measuring any reader on this set. Its executable SHA-256 was `777a12adaaf7634366f7d95b8edc3a67a6ba45811a678819b1e1ea28825929a1`. The 134 source files had distinct SHA-256 digests. None matched any of the 1,199 earlier inputs.

The runner samples 134 pages with replacement 10,000 times using seed 500. Each draw uses the same indices for all readers and recomputes F1. The bounds are the 2.5th and 97.5th percentiles of the differences. These intervals assume independent pages. They cannot account for shared templates or choices made by the fixture authors.

## What the comparison measures

[Readeck Go Readability v2.1.3](https://codeberg.org/readeck/go-readability/src/commit/66bcc21111f5de540fe6a19943055c673054f918/test-pages) supplies 134 pairs of saved pages and expected HTML. We used every pair. The expected markup reflects one reader's regression tests. It can reward that reader's choices about headings, captions, and navigation, even when another choice would suit a particular task. Treat agreement as a proxy for article extraction quality. The scores say nothing about metadata, DOM fidelity, JavaScript rendering, network fetches, or throughput.

The [runner](run.py) parses `expected.html` with lxml 6.2.1 and libxml2 2.14.6, removes `script`, `style`, `template`, and `noscript` elements, and joins the remaining body text nodes with spaces. This can split a word across inline elements. It reads no expected metadata. Each Spider version reads the same local `source.html` bytes in a fresh process with `article FILE --text`. Trafilatura receives the same decoded HTML in CPython 3.12.14 through `trafilatura.extract(html, include_comments=False)`.

We reuse the [article scoring rules](../articles/README.md#scoring). Each overlapping sequence of four case-sensitive Unicode `\w+` tokens counts once per occurrence. A shorter nonempty text contributes one sequence. For each page, precision measures how many predicted sequences occur in the reference. Recall measures how many reference sequences the reader found. F1 is the harmonic mean of the page-average precision and recall. The precision average excludes empty predictions. The recall average excludes empty references and gives empty predictions zero on nonempty references. Exact means the complete token sequences match.

Spider exit code 1 with no text counts as an abstention. Other unsuccessful exits, invalid UTF-8 output, a CLI timeout after 30 seconds, or a Python exception count as errors. Both abstentions and errors enter scoring as empty predictions.

## Verify the results offline

Run from the repository root with Python 3.12. Verification needs only the standard library and the repository files.

```sh
python3 -I -B benchmarks/readability/run.py --verify
```

The [saved results](results.json) include fixture directory names, input and expected-file SHA-256 digests, reference token counts, executable hashes, reader versions, and aggregate output hashes. Each reader's rows follow the same fixture order. Each row gives the counts of matched, extra, and missing sequences, then an exact-match flag. The verifier checks the manifest, count consistency, and overlap with previous inputs, and recomputes the scores and intervals. To check extraction itself, rerun the readers.

## Run the readers

Use Python 3.12, Go 1.23 or newer, and executables for Spider 0.6.0 at `./spider` and [Spider 0.5.0](https://github.com/mstuart/blood-spider/releases/tag/v0.5.0) at `./spider-0.5.0`. These setup commands download the pinned corpus and Python dependencies. The measurement itself runs on local inputs.

```sh
work=$(mktemp -d)
module=codeberg.org/readeck/go-readability/v2@v2.1.3
go mod download "$module"
pages="$(go env GOMODCACHE)/$module/test-pages"
python3.12 -m venv "$work/env"
py="$work/env/bin/python"
"$py" -m pip install -r benchmarks/articles/requirements.txt
"$py" -I -B benchmarks/readability/run.py "$pages" \
  --spider ./spider --baseline ./spider-0.5.0 --output "$work/results.json"
python3 -I -B benchmarks/readability/run.py --verify "$work/results.json"
```

Compare `readers` → `rows` and `scores` with the saved results. Different builds can change executable hashes. The runner verifies both files in every fixture pair before invoking any reader and writes only to a new output file.

## Check overlap with earlier corpora

[Previous input hashes](previous.json) cover all 181 [Scrapinghub](../articles/) and 1,018 [Trafilatura](../snippets/) pages after the decoding used by each earlier benchmark. Exact input hashes cannot detect changed copies, common publishers, reused templates, or different encodings of a page. These public fixtures may have been familiar to developers of other readers.

To reproduce the previous hashes, use Git and the same Python environment as above. This downloads both earlier corpora.

```sh
git init -q "$work/articles"
git -C "$work/articles" fetch --depth 1 https://github.com/scrapinghub/article-extraction-benchmark.git 4a3bc979f76c0df73cb95fe272e2fc1b96f9f010
git init -q "$work/snippets"
git -C "$work/snippets" fetch --depth 1 https://github.com/adbar/trafilatura.git e61339457c096b7efb090dc22ea6fd543a73b4e6
"$py" -I -B benchmarks/readability/run.py --verify --check-prior "$work/articles" "$work/snippets"
```
