# Read technical articles without the surrounding site

The [screen](screen.py) paired **13 of 46 sources** with deployed HTML on three sites. Eleven come from Phoenix Code, one from Surya Avala and one from AgStack. The [source revisions and licenses](sources.json), [file lists](trees.json) and [selection manifest](manifest.json) identify each original. The comparison uses locally saved HTML and the authors' Markdown. It doesn't fetch pages at runtime.

Use the [protocol](PROTOCOL.md) to interpret this small pilot. A page average gives Phoenix Code 11 of 13 votes. A site average gives each of the two single pages as much weight as all 11 Phoenix Code articles. Inspect each site separately.

## What the screen excluded

The reference builder rejected 19 imports or exports, 10 files with unsupported inline or block HTML, two template directives and two expressions. Each file counts once, under its first rejection reason. [The projection rules](reference.py) preserve code blocks but skip image descriptions. A page can use static HTML that these rules reject. No reader output influenced these exclusions.

All 13 remaining pairs passed the support and overlap checks. Two independent runs produced the same manifest. The comparison checks 15,030 previous article records, including earlier exclusions, and excludes the site of the Rust title benchmark. This inventory cannot detect every shared template or identify material used to train other readers.

## Verify the manifest

From the repository root, use the Python 3.12 standard library to check the recorded membership and score calculations. These commands use synthetic examples and file hashes. They don't need the original pages.

```sh
t=benchmarks/technical
python3 -IBS "$t/compare.py" --select
python3 -IBS "$t/test_compare.py"
python3 -IBS "$t/test_score.py"
```

## Reproduce the selection

Follow the [ISPRAS setup](../ispras/README.md#reproduce-the-selection) to prepare the earlier archives and Python environment. Use a separate, private workspace outside the repository. Install Markdown-It-Py 4.0.0 with mdurl 0.1.2 in that environment. To run Mozilla Readability, use Node.js 24 and the existing [npm lockfile](../snippets/readers/readability-js/package-lock.json).

Use full local Git mirrors containing the source and deployment commits from [sources.json](sources.json), in that file's order. Set `phcode`, `surya` and `agstack` to their paths. The [preparation script](prepare.py) needs a Git version that supports `--no-lazy-fetch`. It checks each deployment message and both file lists, then reads only the source and eligible HTML blobs. It never checks out or builds a site.

Disable network access before reading any input. Keep the original files and reference text outside Git.

```sh
python3 -IBS "$t/prepare.py" --mirrors "$phcode" "$surya" "$agstack" \
  --output "$work/blobs"
for name in first second; do
  "$py" -IB "$t/screen.py" --blobs "$work/blobs" --ispras "$work/russian.json" \
    --publishers "$archive" --full "$work/regions.jsonl.gz" \
    --webmain "$work/webmain.jsonl" --archive "$work/waddle.tar.gz" \
    --wcxb "$work/wcxb" --articles "$articles" --snippets "$snippets" \
    --readability "$readability" --dragnet "$dragnet" \
    --output "$work/$name.json"
done
cmp "$work/first.json" "$work/second.json"
cmp "$work/first.json" "$t/manifest.json"
```

Each record in `paths` maps a source identifier to the zero-based publisher index, source path and deployment path. A missing route has a null deployment path. The six columns in `retained` identify the site, raw HTML, decoded HTML, source projection, normalized reference words and word count. The raw and decoded HTML hashes match because every retained page is UTF-8.

## Check the adapters before measuring

Set `NODE_PATH` to the absolute path of the locked `node_modules` directory and `SPIDER_043` to the verified Linux x86-64 executable. Keep network access disabled. These tests use synthetic documents.

```sh
export NODE_PATH SPIDER_043
for file in "$t"/test_*.py; do "$py" -IB "$file"; done
node --test "$t/readability.test.mjs"
```

The adapters give each reader the same HTML, with ten seconds per page in a fresh process. Spider receives a temporary file. Trafilatura and Readability receive bytes on standard input. The [JavaScript adapter](readability.mjs) separates adjacent block elements that would otherwise join words. Empty results, errors, timeouts and size rejections receive zero. Word F1 counts repeated matches only up to their frequency in the reference. Four-word F1 also requires local word order. Neither metric tests whether an extracted code sample compiles.
