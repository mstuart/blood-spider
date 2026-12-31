# Check for repeated preview cards in articles

The 0.16 development reader removed a run of preview cards from one [previously scored WCXB page](../depth/README.md). It returned 1,282 fewer extra words and matched 27 fewer reference words. **The page still needs review.** Fewer than half of the remaining words matched the reference.

| Reader on page `5210` | Word precision | Word recall | Word F1 | Extra words | Missing words | Matching four-token sequences |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.15 development | 23.94% | 67.51% | 0.3534 | 1,875 | 284 | 418 |
| 0.16 development | 48.70% | 64.42% | 0.5547 | 593 | 311 | 418 |

This is a regression check. We examined the earlier reader's output structure, including the repeated labels on this page, before writing the filter. We used earlier development data and generated HTML to test when repeated text belongs in the article. The comparison cannot establish accuracy on new sites.

The other 149 pages kept the same output hashes and scores. Across all 150 pages, mean word F1 rose from 0.9529 to 0.9542 and four-token F1 rose from 0.9538 to 0.9545. Both runs matched 34 token sequences exactly, abstained once and reported no execution errors. Required and unwanted snippet rates stayed at 93.11% and 5.33%.

## Check the rule on local examples

A repeated heading or prompt can belong in an interview, timetable or set of instructions. The [reader](../../src/article.blood) looks for at least three adjacent cards. Each must have a short title printed twice, a short description and the same closing label. The chosen region must also contain at least two substantial paragraphs outside those cards. The rule checks passage structure at any nesting depth. It uses no site or language identifiers.

This rule can retain cards that lack duplicated titles. It can also remove intentional repetitions with the same structure. Check a sample if your articles contain collections of items.

Run from the repository root with Python 3.12 and a trusted Spider executable. These commands need only the standard library.

```sh
python3 -I -B benchmarks/cards/check.py ./spider
python3 -I -B benchmarks/cards/run.py --verify
```

The first command generates local pages and checks text and JSON output. It covers cards before, between and after paragraphs, nesting through 1,000 wrappers, standalone collections, repeated prompts and the 20,000-passage boundary.

The second command checks the SHA-256 hashes of the [original scores](../wcxb/results.json), [depth changes](../depth/results.json) and [card changes](results.json). It reconstructs all 150 rows in memory, recomputes the scores and reports one changed page. See the [scoring protocol](../wcxb/PROTOCOL.md) for the original sample, metrics and license.

## Replay a build

Follow the [WCXB download instructions](../wcxb/README.md#replay-a-release-binary) to get the pinned Git repository. Run the following command with the data in `$work/wcxb`.

```sh
python3 -I -B benchmarks/cards/run.py --wcxb "$work/wcxb" --replay ./spider
```

Expect `150 pages matched`. The verifier checks each input, reference, status, count and output hash. It runs the local executable once per page with a 30-second timeout. A mismatch lists the affected IDs.

The measured prototype reported `spider 0.15.0`. Its SHA-256 is in the [record](results.json). The replay accepts other builds that reproduce the same rows. The record contains metrics and hashes derived from Murrough Foley's [WCXB](https://github.com/Murrough-Foley/web-content-extraction-benchmark/tree/c039d5ee9f5a3a984a0e167e63aacd04e76e78a9) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
