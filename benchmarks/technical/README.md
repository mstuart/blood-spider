# Read technical articles without the surrounding site

The [screen](screen.py) paired **13 of 46 sources** with deployed HTML on three sites. Eleven come from Phoenix Code, one from Surya Avala and one from AgStack. The [source revisions and licenses](sources.json), [file lists](trees.json) and [selection manifest](manifest.json) identify each original. The comparison uses locally saved HTML and the authors' Markdown. It doesn't fetch pages at runtime.

Use the [protocol](PROTOCOL.md) to interpret this small pilot. A page average gives Phoenix Code 11 of 13 votes. A site average gives each of the two single pages as much weight as all 11 Phoenix Code articles. Inspect each site separately.

## What the first run recovered

All three readers returned text for all 13 pages. Each cell gives word F1 followed by four-word F1. Higher scores mean more overlap with the author's Markdown.

| Publisher | Pages | Spider 0.43.0 | Trafilatura 2.4.0 | Readability 0.6.0 |
| --- | ---: | ---: | ---: | ---: |
| Phoenix Code | 11 | 0.9545 / 0.9372 | 0.9849 / 0.9844 | 0.9978 / 0.9956 |
| Surya Avala | 1 | 1.0000 / 1.0000 | 0.9701 / 0.9700 | 1.0000 / 1.0000 |
| AgStack | 1 | 0.9926 / 0.9926 | 0.9987 / 0.9987 | 0.9926 / 0.9926 |
| Equal weight per site | 3 sites | 0.9824 / 0.9766 | 0.9846 / 0.9844 | 0.9968 / 0.9961 |
| Equal weight per page | 13 | 0.9610 / 0.9463 | 0.9849 / 0.9844 | 0.9976 / 0.9957 |

On word F1, Spider beat Trafilatura on five pages and lost on eight. On four-word F1, it won twice and lost 11 times. Against Readability, Spider won once, lost ten times and tied twice on both measures.

For a release note or tutorial, check the linked lists and short cells in tables. On one Phoenix Code page, every one of the 354 words Spider returned matched the reference, but the reader left out 137 words. Short links that look like navigation can be part of the article. Neither average predicts accuracy on other sites.

We [froze the inputs and readers](freeze.json) before the [first measurement](results.json) and reproduced all 39 outputs before inspecting the differences. Treat these pages as development data for every later comparison.

## Which passages did 0.46 recover?

On this [development repeat](layouts46.json), ten Phoenix Code pages gained 483 matching words and 572 matching four-word sequences. The other three pages stayed unchanged. Restoring one missing passage can also restore sequences that cross its boundaries.

| Weighting | Spider 0.46 | Trafilatura 2.4.0 | Readability 0.6.0 |
| --- | ---: | ---: | ---: |
| Phoenix Code, 11 pages | 1.0000 / 1.0000 | 0.9849 / 0.9844 | 0.9978 / 0.9956 |
| Surya Avala, 1 page | 1.0000 / 1.0000 | 0.9701 / 0.9700 | 1.0000 / 1.0000 |
| AgStack, 1 page | 0.9926 / 0.9926 | 0.9987 / 0.9987 | 0.9926 / 0.9926 |
| Mean across sites | 0.9975 / 0.9975 | 0.9846 / 0.9844 | 0.9968 / 0.9961 |
| Mean across pages | 0.9994 / 0.9994 | 0.9849 / 0.9844 | 0.9976 / 0.9957 |

Each cell gives word F1 followed by four-word F1. All readers returned text on all 13 pages. For each metric Spider won 12 times against Trafilatura and lost on AgStack, where it included 17 extra words. Against Readability it won three times and tied ten times. We used these articles to find the missing list items, headings and table cells. The scores measure that fix on known pages. A perfect text score can still hide broken links or lost formatting.

## Compare a later build

[Spider 0.45](layouts45.json) reproduced all 13 Spider outputs from 0.43, including whitespace. The [development runner](development.py) reads the same local HTML and scores the current Spider executable against the original references. It carries forward the first Trafilatura and Readability results. It rejects changed peers or missing pages.

```sh
t=benchmarks/technical
python3 -IBS "$t/development.py" --verify "$t/layouts45.json"
python3 -IBS "$t/development.py" --verify "$t/layouts46.json"
"$py" -IB "$t/development.py" --blobs "$work/blobs" --spider ./spider \
  --measure "$work/current.json"
"$py" -IB "$t/development.py" --blobs "$work/blobs" --spider ./spider \
  --replay "$work/current.json"
```

Use a new output path for each measurement. Replay requires the same binary as the measurement. The commands below explain how to prepare the blobs and Python environment.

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

## Check the first results

From the repository root, check the source manifest and recompute all scores from the saved counts. These commands need only the Python standard library.

```sh
t=benchmarks/technical
python3 -IBS "$t/compare.py" --select
python3 -IBS "$t/compare.py" --verify "$t/results.json"
```

To check the extracted text too, use the local blobs from preparation. Run the three readers offline with the exact executable and dependency versions in [freeze.json](freeze.json). The replay compares statuses, output digests, token counts and summaries. Changing even the Python or Node.js executable can prevent an exact replay.

```sh
"$py" -IB "$t/compare.py" --replay "$t/results.json" --blobs "$work/blobs" --spider "$SPIDER_043"
```
