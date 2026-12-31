# Choose between article text and Markdown

If you need plain text, use `article FILE --text`. If you need a section with headings, tables and links, try `markdown FILE --main`. The full Markdown conversion is a better fit for a directory whose links sit inside navigation.

## What changed in Spider 0.25.0

We used all 176 pages from the [first comparison](RESULTS.md) to measure the changes. These are development results on known pages. We kept 212 pages separate for [the subsequent comparison](PROSPECTIVE_RESULTS.md).

| Mode | Word F1 | Four-token F1 | Better | Worse | Errors |
| --- | ---: | ---: | ---: | ---: | ---: |
| Article | 0.8617 | 0.8451 | 3 | 0 | 1 |
| Article with `--large-file` | 0.8674 | 0.8508 | 4 | 0 | 0 |
| Full Markdown | 0.7267 | 0.7113 | 0 | 0 | 3 |
| Markdown with `--main` | 0.8257 | 0.8074 | 154 | 4 | 3 |
| Markdown with both flags | 0.8313 | 0.8131 | 155 | 4 | 2 |

The counts compare word F1 on each page with the corresponding Spider 0.23.0 command, either article text or full Markdown. Each page has equal weight. Errors score zero. The Markdown scores measure predicted text after rendering, so they can miss broken layout, links and code indentation.

The article reader recovered three stories. One layout put paragraphs directly under the page body next to a smaller container. Another grouped text under subheadings. The other 173 results stayed the same with the default file limit. Two pages returned no article text even with the larger limit.

The [main content filter](../../docs/query.md#keep-the-main-content) removed menus and sidebars. It also lost useful text on four pages. In one, a nested main section left out part of the surrounding article. The full conversion matched the earlier output on all 176 pages.

The [Trafilatura 2.4 baseline](RESULTS.md) scored 0.8528 for text and 0.8532 for Markdown. Trafilatura still had the higher mean Markdown score. The article reader now has a higher mean on these pages. We used the misses to design it, so that difference cannot establish which reader will work better on new sites.

## Reproduce each mode

The [archive](development.json) records the build digest and every change from [the first run](results.json). Check both files offline with Python 3.12.

```sh
python3 -I -B benchmarks/webmain/run.py --verify benchmarks/webmain/results.json
python3 -I -B benchmarks/webmain/development.py --verify
```

For a live replay, follow the [environment and download steps](MEASUREMENT.md#reproduce-the-measurement). Use a [Spider 0.25.0 binary](https://github.com/mstuart/blood-spider/releases/tag/v0.25.0). The script compares each output digest, status and overlap count in all five modes.

```sh
"$py" -I -B benchmarks/webmain/development.py --replay ./spider --corpus "$work/webmain.jsonl"
```

Use `--diagnose` in place of `--replay` to score a different build without changing the archive. The script selects the same 176 pages and ignores all other page bodies.
