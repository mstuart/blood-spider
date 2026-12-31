# Test article extraction on unfamiliar publishers

Trafilatura led Spider 0.37 by 0.1221 in word F1 averaged by site. [Read the results, including coverage and uncertainty](RESULTS.md).

The [selection and scoring plan](PROTOCOL.md) fixes the article collection, exclusion tests and reader settings. The [source repository](https://github.com/AndyTheFactory/article-extraction-dataset/tree/cf3e2959ffc4fde13e0714d2b6d50c2bd220ed3b) contains a second export of the same collection. Use only `news_articles.json` with its 424 files. The source project lists Apache 2.0. The articles may carry separate rights. Keep the archive, article text and reader output outside Git.

See the [0.39 prose comparison](PROSE.md) for later development on these pages.

## Which articles qualified?

Two offline selections produced [identical manifests](manifest.json). The screen kept **191 articles from 97 registrable sites**, with 199,529 reference tokens. Ninety-four sites contribute two articles each. Three sites contribute one each. We give every site equal weight. For the interval, order the site means by the SHA-256 digest of the site. Wins, losses and ties count pages.

The retained HTML totals 68,928,908 bytes. The largest file has 2,342,963 bytes. All 191 fit Spider's 4 MiB saved-file limit. Other parser limits can still reject a page. Every rejection counts toward the result.

We excluded 233 records. Of those, 223 shared a site with earlier material, 13 had missing or conflicting site evidence and six had too little reference text in the saved page. Nine records failed two checks. The earlier pool includes all screened records, even if no reader ran on them.

This screen addresses overlap with Spider's recorded evaluation corpora. Shared publishing software can still make unrelated sites look similar. We have no record of what the authors of other readers may have seen.

## Reproduce the selection

Start at the repository root. Set up [the earlier page collections](../regions/README.md#screen-the-full-release) and [Python 3.12.14 on Linux x86-64](../regions/EXPERIMENT.md#prepare-the-environment). Keep those paths and packages, including the full compressed WebMainBench file. Set `py` to the Python executable in the virtual environment and `work` to a directory outside the checkout.

```sh
r=benchmarks/publishers
revision=cf3e2959ffc4fde13e0714d2b6d50c2bd220ed3b
archive="$work/news.tar.gz"
curl -fsSL "https://codeload.github.com/AndyTheFactory/article-extraction-dataset/tar.gz/$revision" \
  -o "$archive"
"$py" -I -B "$r/test.py"
python3 -I -B -S "$r/test_compare.py"
```

Run the screen offline. It reads archive members in memory and checks the published file inventory. Each record's `html_file` value is a filename stem. Its input is `html/STEM.html`. The screen refuses missing, extra or duplicate assignments. It does not contact a publisher or call a reader.

```sh
"$py" -I -B "$r/screen.py" \
  --source "$archive" --full "$work/regions.jsonl.gz" \
  --webmain "$work/webmain.jsonl" --archive "$work/waddle.tar.gz" \
  --wcxb "$work/wcxb" --articles "$articles" --snippets "$snippets" \
  --readability "$readability" --dragnet "$dragnet" \
  --output "$work/publishers.json"
cmp "$work/publishers.json" "$r/manifest.json"
python3 -I -B -S "$r/compare.py" --select
```

The manifest records a digest of each HTML path and the reasons for every exclusion. A retained row lists the site, the raw HTML, the UTF-8 reader input, the original text and the token sequence by digest, followed by the number of reference tokens. The raw and input digests must agree.

## Check the official releases

Get both Linux x86-64 archives and their checksum lists from GitHub. Use a separate directory for each release. The comparison tool checks the archives, executable versions and digests. The hashes depend on a trusted copy of the release files.

```sh
for version in 0.36.0 0.37.0
do
  mkdir -p "$work/$version"
  gh release download "v$version" --repo mstuart/blood-spider \
    --dir "$work/$version" --pattern SHA256SUMS.txt \
    --pattern "blood-spider-$version-linux-x86_64.tar.gz"
done
python3 -I -B -S "$r/compare.py" --check-freeze
```

The recorded freeze commits to the code, dependency versions, membership, executable digests and scoring rules. When preparing the first comparison, use `--freeze --releases "$work"` once, then commit the freeze and all listed inputs. Do not replace an existing freeze. The measurement requires the same files at Git HEAD.

## Check the predictions

Use `--verify` to recompute the scores and intervals from counts with the Python standard library. Use `--replay` to check actual predictions offline. It reads the complete archive and verifies each retained input and reference before scoring.

```sh
python3 -I -B -S "$r/compare.py" --verify "$r/results.json"
"$py" -I -B "$r/compare.py" --replay "$r/results.json" \
  --source "$archive" --releases "$work"
```

To record a separate run, use `--measure "$work/new-publisher-report.json"` in place of `--replay "$r/results.json"`. Choose a new file. Keep the published comparison intact.
