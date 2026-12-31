# Check recovered articles in populated layouts

The 0.17 development reader returned text on two of the [ten pages Spider 0.16.0 skipped](../reserved/README.md). The other 328 pages kept their original output hashes, statuses and counts. Neither reader reported execution errors.

| Reader | Mean word F1 | Precision | Recall | Four-token F1 | Exact pages | Abstentions |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Spider 0.16.0 | 0.9225 | 0.9159 | 0.9441 | 0.9327 | 66 | 10 |
| 0.17 development | 0.9284 | 0.9219 | 0.9500 | 0.9358 | 66 | 8 |

Page `0036` matched 490 words and missed 32 with no extra words. Page `0496` matched 3,025 words, missed 14 and included 91 extra words. The two outputs each contained four required snippets and no unwanted snippets.

This is a **regression check**. We inspected the HTML structure of the ten missed pages during development. The 330 pages all have article references and cannot measure false positives on non-articles. The separate 295-page reserve remains unscored.

Some sites keep a placeholder class after inserting the story. The [reader](../../src/article.blood) can retry a populated layout when the first walk found no scored text. It looks for a single heading and a distinct article or content region with at least three substantial paragraphs. The [tests](../../src/article_tests.blood) cover actual controls, hidden content, duplicate headings and competing stories.

## Verify the results

Run from the repository root with Python 3.12. The offline verifier checks the [earlier comparison](../reserved/results.json) and [two changed rows](results.json) by SHA-256. It applies the changes in memory and recomputes the aggregate scores.

```sh
python3 -I -B benchmarks/slots/run.py --verify
```

To check a trusted Spider executable, use the [pinned WCXB repository](../wcxb/README.md#replay-a-release-binary) at `$work/wcxb`. The replay runs `article FILE --text` on each of the 330 selected inputs. Expect `330 pages matched`. A changed output hash, status or count fails the replay.

```sh
python3 -I -B benchmarks/slots/run.py --wcxb "$work/wcxb" --replay ./spider
```

The measured prototype reported `spider 0.16.0`. Its SHA-256 appears in the record. The prototype predates two safeguards that protect an earlier successful layout recovery and exclude form roles. Replay the integrated build to verify the same page results.

The record contains metrics and hashes derived from Murrough Foley's [WCXB](https://github.com/Murrough-Foley/web-content-extraction-benchmark/tree/c039d5ee9f5a3a984a0e167e63aacd04e76e78a9) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The [split guide](../reserved/README.md) describes selection and scoring.
