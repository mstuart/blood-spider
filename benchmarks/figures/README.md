# Keep data tables inside article figures

A `figure` element can contain a table instead of a photograph. The [reader](../../src/article.blood) now accepts a single data table directly inside a figure in an article. It uses the same grid checks as the Markdown renderer. The table must have at least two rows and two columns, consistent row widths, no row or column spans, and no nested tables or preformatted blocks. Row and cell visibility checks still apply.

Outside galleries, Spider still skips ordinary photographs, mixed image and table figures, figure captions, and tables marked for presentation. It preserves table row order and puts spaces between cell values. The output is plain text and cannot preserve the full visual layout. Unmarked layout tables can resemble data grids.

## Verify the results

Run from the repository root with Python 3.12. The first command uses only saved metrics. The second runs a trusted Spider executable against generated HTML and checks text and JSON output.

```sh
python3 -I -B benchmarks/figures/run.py --verify
python3 -I -B benchmarks/figures/check.py ./spider
```

To check a release against all 480 previously scored inputs, use the [pinned WCXB Git repository](../wcxb/README.md#replay-a-release-binary) at `$work/wcxb`. No other corpora or Python packages are required.

```sh
python3 -I -B benchmarks/figures/run.py --replay ./spider --wcxb "$work/wcxb"
```

Expect `480 pages matched`. Spider checks the output hash, status, and counts on every page. The [layout snapshot](results-layouts.json) changes two articles on the 150-page replay. Together with the [other article groups](../reader_examples/), these are previously scored examples. They measure regressions. Use `--snapshot supplements` to replay the previous reader.

The [endnote snapshot](results-supplements.json) changes one development article. An empty note with a return link interrupted a long list. Spider now checks every item's markup and counts only notes with text against the extracted passages. It dropped 2,055 extra words and lost 40 matching words. Word F1 rose from 0.827 to 0.976. It removed 2,095 extra four-token sequences and lost no matching sequences. The other 329 development pages and all 150 comparison pages matched the grid snapshot.

Use `--snapshot grids` to check the previous reader. The [grid snapshot](results-grids.json) changes two development pages. It drops 462 extra words without losing any reference words or four-token matches. The other 328 development pages and all 150 comparison pages match the previous snapshot.

Use `--snapshot menus` for the guide reader. Its [menu snapshot](results-menus.json) differs from the previous one on a single development page. Removing a repeated menu raised word F1 from 0.764 to 0.992. Spider dropped 1,944 extra words and lost 15 matched words. All 150 comparison outputs stayed identical.

Use `--snapshot boundaries` to check the [previous snapshot](results-boundaries.json). It records five changes on 330 development pages and one on the other 150 since 0.70. All six improved on both page-level measures. One lost two matched words. [See the comparison](../wcxb/boundaries/#what-changed-since-070). To check the [0.70 snapshot](results70.json), add `--snapshot 0.70`. That snapshot includes [four gains and two losses](../regions/READERS70.md#when-did-the-story-change). The other 474 outputs match 0.69. To check the [0.69 snapshot](results69.json), add `--snapshot 0.69`.

For Spider 0.67 or 0.68, add `--snapshot 0.67`. Both versions use [the same answers](results67.json). Use `--snapshot 0.66` or `--snapshot 0.65` with the matching executable to verify the [0.66](results66.json) or [0.65](results65.json) results. Use `--historical` for the original figure snapshot through 0.64. The offline verifier checks every snapshot.

## Check a Linux release before publishing

The [distribution workflow](../../.github/workflows/release.yml) checks the extracted Linux x86-64 CLI on 2,600 saved page inputs. The attached `reader.json` covers [1,333 inputs](../replay_reader.py). The job log covers [492 Dragnet pages](../unseen/), the 480 WCXB pages above and [295 more WCXB articles](../prospective/DEVELOPMENT.md). Spider also checks collections and controls separately.

To repeat the Dragnet and WCXB checks, use Bash, curl, Git, and Python 3.12 on Linux. Run the following command from the repository root with the CLI at `./spider`. It downloads the pinned datasets to a temporary directory, verifies their contents, and removes the directory when it finishes.

```sh
bash scripts/check_layouts.sh ./spider
```

## Interpret the comparison

The two sets use the [same word and four-token metrics](../wcxb/PROTOCOL.md). The `dev` rows start from the [330-page layout results](../slots/). The `test` rows start from the [150-page preview card results](../cards/). We diagnosed misses on these pages before development, so these are regression checks. We left all 295 reserved articles unscored during the original figure study. The [0.70 comparison](../regions/READERS70.md) includes their later results.

The archive records an early build of the 0.17.1 changes that still reported `spider 0.17.0`. Its SHA-256 identifies the binary. Replays check the output of each page independently of the version string.

| Set | Changed pages | Word F1 before | Word F1 after | Four-token F1 before | Four-token F1 after |
| --- | ---: | ---: | ---: | ---: | ---: |
| Development | 5 of 330 | 0.928423 | 0.930363 | 0.935778 | 0.937384 |
| Test | 4 of 150 | 0.954194 | 0.955280 | 0.954470 | 0.955676 |

Word F1 rose on all nine changed pages. The reader matched 3,677 additional reference words and returned 78 extra words. One development page accounted for 2,245 of the new matches. Average word precision rose from 0.921910 to 0.922078 on development and fell from 0.960099 to 0.960020 on test. The two sets still have eight and one abstentions respectively, with no execution errors. The exact match counts stayed at 66 and 34.

The comparison uses HTML and reviewed reference text from Murrough Foley's [WCXB](https://github.com/Murrough-Foley/web-content-extraction-benchmark/tree/c039d5ee9f5a3a984a0e167e63aacd04e76e78a9) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The report contains only hashes and derived counts. Each changed row follows the columns of its original WCXB archive.
