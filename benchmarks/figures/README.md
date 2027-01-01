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

For 0.65, expect `480 pages matched`. The [current results](results65.json) include the [two recovered articles](../wcxb/guides65/). Both changes are in the 330 development pages. All 150 other articles retained their previous output hashes, counts, and statuses. The release gate compares the entire replay with this reviewed snapshot.

To check a binary that predates the 0.65 change against the original figure snapshot, add `--historical` to the replay command. The offline verifier checks both snapshots. The runner checks every output hash, status and count against the prior reports plus the [changed rows](results.json). It reads only the selected WCXB blobs. To record a separate comparison, replace `--replay ./spider` with `--measure ./spider --output "$work/tables.json"`. The file must be new.

## Check a Linux release before publishing

The [distribution workflow](../../.github/workflows/release.yml) runs the extracted Linux x86-64 CLI on 2,305 saved pages. The attached `reader.json` covers [the first 1,333](../replay_reader.py). The job log includes independent checks against the [492 Dragnet pages](../unseen/) and the 480 WCXB pages above.

To repeat just these last two checks, use Bash, curl, Git, and Python 3.12 on Linux. Run the following command from the repository root with the CLI at `./spider`. It downloads the pinned datasets to a temporary directory, verifies their contents, and removes the directory when it finishes.

```sh
bash scripts/check_layouts.sh ./spider
```

## Interpret the comparison

The two sets use the [same word and four-token metrics](../wcxb/PROTOCOL.md). The `dev` rows start from the [330-page layout results](../slots/). The `test` rows start from the [150-page preview card results](../cards/). We diagnosed misses on these pages before development, so these are regression checks. We left all 295 reserved articles unscored.

The archive records an early build of the 0.17.1 changes that still reported `spider 0.17.0`. Its SHA-256 identifies the binary. Replays check the output of each page independently of the version string.

| Set | Changed pages | Word F1 before | Word F1 after | Four-token F1 before | Four-token F1 after |
| --- | ---: | ---: | ---: | ---: | ---: |
| Development | 5 of 330 | 0.928423 | 0.930363 | 0.935778 | 0.937384 |
| Test | 4 of 150 | 0.954194 | 0.955280 | 0.954470 | 0.955676 |

Word F1 rose on all nine changed pages. The reader matched 3,677 additional reference words and returned 78 extra words. One development page accounted for 2,245 of the new matches. Average word precision rose from 0.921910 to 0.922078 on development and fell from 0.960099 to 0.960020 on test. The two sets still have eight and one abstentions respectively, with no execution errors. The exact match counts stayed at 66 and 34.

The comparison uses HTML and reviewed reference text from Murrough Foley's [WCXB](https://github.com/Murrough-Foley/web-content-extraction-benchmark/tree/c039d5ee9f5a3a984a0e167e63aacd04e76e78a9) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The report contains only hashes and derived counts. Each changed row follows the columns of its original WCXB archive.
