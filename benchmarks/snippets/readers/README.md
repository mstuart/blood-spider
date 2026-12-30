# Reproduce the comparison

This comparison covers four open-source readers on the same UTF-8 files. The [counts](comparisons.json) include results for all 1,018 pages, the 388 pages used to improve Spider and the remaining 630. These are passage checks. They measure whether specific labeled text survived extraction. They omit fetching and rendering. A reader can include extra text that has no label.

The [release benchmark](../README.md) documents the initial Spider and Trafilatura runs, the subset rule and the release builds. The scripts below reuse the release's measurements and add fresh default runs of [Readeck Go Readability](readability-go/README.md) and [Mozilla Readability](readability-js/README.md). Prior use of this dataset by other implementations is unknown. Trafilatura uses the collection as a regression test. Spider used 388 pages after its first measurement.

## Results

| Reader | F1 on 630 pages | F1 on all 1,018 | Missed on all | Extra on all | Empty pages |
| --- | ---: | ---: | ---: | ---: | ---: |
| Trafilatura 2.4.0 · Python | 0.9216 | 0.9230 | 127 | 349 | 0 |
| Blood Spider 0.5.0 · Blood | 0.9144 | 0.9167 | 173 | 337 | 18 |
| Readeck Readability 2.1.3 · Go | 0.8983 | 0.8971 | 172 | 472 | 2 |
| Mozilla Readability 0.6.0 · JavaScript | 0.8969 | 0.8955 | 181 | 472 | 2 |

“Missed” counts required snippets the reader left out. “Extra” counts unwanted snippets it kept. All 1,018 pages include 2,979 required and 2,810 unwanted passages. The 630-page subset excludes the 388 pages used to revise Spider. We already knew Spider’s initial aggregate result when we split the corpus. German accounts for 689 of the 1,018 pages.

On the 630 pages, Spider kept the fewest unwanted snippets (211) but missed the most required snippets (113). That trade-off matters if you need complete text for search. In this group, Trafilatura missed 80 required snippets and kept 220 unwanted ones.

A blank output, including a parser error, loses every positive label for that page. Spider returned 17 abstentions and one limit error. Go Readability returned two empty results, including one parser error. Mozilla returned two blanks without throwing.

## Run the two additional readers

Start in this folder with Python 3.12, Node.js 24, Go 1.27.5, Git and a POSIX shell. The setup commands need a connection. Page content stays in the temporary directory. Use a trusted machine with enough space for the public corpus and dependencies.

```sh
work=$(mktemp -d)
git init -q "$work/corpus"
git -C "$work/corpus" fetch --depth 1 https://github.com/adbar/trafilatura.git e61339457c096b7efb090dc22ea6fd543a73b4e6
python3.12 -m venv "$work/env"
py="$work/env/bin/python"
"$py" -m pip install -r ../../articles/requirements.txt
cp -R readability-js "$work/js"
npm ci --prefix "$work/js" --ignore-scripts
(cd readability-go && CGO_ENABLED=0 go build -mod=readonly -trimpath -buildvcs=false -o "$work/go-reader" .)
```

Run the following commands offline. The input builder verifies the corpus fingerprint. Both readers use default settings and produce one string per page. A failure contributes an empty string. The scorer keeps those failures in the totals.

```sh
"$py" -I -B inputs.py "$work/corpus" "$work/pages"
"$work/go-reader" "$work/pages" "$work/go-issues.json" > "$work/go.json"
node "$work/js/extract.mjs" "$work/pages" "$work/js.json" "$work/js-issues.json"
"$py" -I -B score.py "$work/corpus" \
  --go "$work/go.json" --go-issues "$work/go-issues.json" \
  --js "$work/js.json" --js-issues "$work/js-issues.json" \
  --output "$work/comparisons.json"
cmp comparisons.json "$work/comparisons.json"
```

If the file comparison fails, compare `scores` and `extra_readers` to see which pages changed.
