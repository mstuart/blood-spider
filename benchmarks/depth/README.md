# Check the article reader on deeply nested pages

The 0.15 development reader returned text for one page that previously hit a limit. **That text needs review.** It included 1,875 extra words and missed 284 of the reference's 874 words. The other 149 pages kept the same output hashes, statuses, and scores.

This regression check reuses [150 WCXB articles from 143 domains](../wcxb/README.md). We knew about the earlier limit error when we developed the change. We used synthetic pages for development and froze the reader before replaying WCXB. The results describe these same articles and cannot establish performance on new domains.

| Reader | Mean word F1 | Four-token F1 | Required snippets found | Unwanted snippets found | Exact pages | Abstentions | Errors |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.14 development | 0.9505 | 0.9549 | 92.78% | 5.17% | 34 | 1 | 1 |
| 0.15 development | 0.9529 | 0.9538 | 93.11% | 5.33% | 34 | 1 | 0 |

On page `5210`, the command changed from exit 2 to exit 0. It matched 590 words, for 23.94% precision, 67.51% recall, and 0.3534 word F1. It also returned one of four unwanted snippets. Review extracted text before relying on exit 0 as a sign of quality.

The [WCXB scoring rules](../wcxb/PROTOCOL.md) give empty predictions zero word F1 and average over all 150 pages. The four-token score omits empty predictions from mean precision. Including the noisy page lowered mean four-token precision enough to outweigh the recall gain.

## Verify the record without the corpus

Run from the repository root with Python 3.12. The commands use only the standard library. Replace `./spider` with a trusted executable.

```sh
python3 -I -B benchmarks/depth/run.py --verify
python3 -I -B benchmarks/depth/scripts/depth.py ./spider
```

The first command checks the pinned [0.14 archive](../wcxb/results.json) and [regression record](results.json). It applies the changed row to the original `candidate` rows in memory, recomputes both sets of scores, and reports one changed page. The original archive defines the row columns.

The second command generates local HTML and checks JSON and text at 128, 129, 512 and 1,024 open elements. It tests rejection of navigation and competing stories, the depth, passage and descendant limits, and diagnostics for malformed markup, oversized files and invalid UTF-8.

## Replay the 150 pages

Use the Git repository from the [WCXB replay instructions](../wcxb/README.md#replay-a-release-binary). With the pinned data already in `$work/wcxb`, the following command runs offline.

```sh
python3 -I -B benchmarks/depth/run.py --wcxb "$work/wcxb" --replay ./spider
```

The verifier checks the original manifest, input and reference hashes. It runs `article FILE --text` in a fresh process per page with a 30-second timeout. Expect `150 pages matched`. A difference in status, output hash, or counts fails the replay and lists affected IDs. The command leaves both archives intact.

The frozen 0.15 prototype reported `spider 0.14.0`. Its executable SHA-256 was `390af3fff8cb76775cc710a74ee38654f7f80a4e81c643fc7c067a20e54a9614`. The replay accepts other builds that reproduce the same rows. We used Murrough Foley's [WCXB](https://github.com/Murrough-Foley/web-content-extraction-benchmark/tree/c039d5ee9f5a3a984a0e167e63aacd04e76e78a9) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The record contains derived metrics and hashes only.
