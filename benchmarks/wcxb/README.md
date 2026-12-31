# Article extraction on new WCXB domains

The 0.14 development reader and Spider 0.13.0 produced identical text hashes and statuses on all **150 articles from 143 domains**. Trafilatura had higher mean word F1. Both Spider builds matched more complete token sequences and returned two empty predictions.

| Reader | Mean word F1 | Precision | Recall | Exact pages | Empty pages |
| --- | ---: | ---: | ---: | ---: | ---: |
| Spider 0.14 development build | 0.9505 | 0.9569 | 0.9602 | 34 | 2 |
| Spider 0.13.0 | 0.9505 | 0.9569 | 0.9602 | 34 | 2 |
| Trafilatura 2.4.0 | 0.9681 | 0.9679 | 0.9762 | 25 | 0 |

The development build scored 0.01760 below Trafilatura. The 95% paired bootstrap interval for Spider minus Trafilatura was −0.04075 to +0.00033. It includes zero, so these data leave the ranking on other domains uncertain. We resampled domains with replacement 10,000 times using seed 1400. Each draw used the same pages and domain repetitions for all readers.

Both Spider builds abstained once and exited with code 2 once. We kept those pages and counted each empty prediction as zero precision, recall, and F1. A separate check of the failed input on the frozen candidate reported `ExtractError.Limit`. The file contained 217,450 bytes of valid UTF-8, below the 2 MiB cap. The message does not identify the specific internal limit. The check left the original scores intact. No Trafilatura call failed or abstained.

## What the numbers measure

Murrough Foley's [WCXB](https://github.com/Murrough-Foley/web-content-extraction-benchmark/tree/c039d5ee9f5a3a984a0e167e63aacd04e76e78a9) provides saved HTML and model-assisted, human-reviewed reference text under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The [protocol](PROTOCOL.md) explains how we filtered its 257 test articles. We excluded 79 inputs duplicated in WCXB development, 2 more matching development URLs, 25 more sharing development domains, and 1 empty reference. The retained articles also passed overlap checks against 1,833 previously used pages. The sample cannot measure rejection of pages without articles.

We froze both builds and the sample before the comparison. The development executable still reported `spider 0.13.0`. The recorded SHA-256 hashes distinguish the binaries.

| Report key | Build | Executable SHA-256 |
| --- | --- | --- |
| `candidate` | 0.14 development | `7600bedaf1629e91d511e9fc7ebb6f47a5d955eebdffa93b2dbd7bc736bd3af5` |
| `previous` | 0.13.0 | `65fa6d0f5dabc8c6d89e0e34d86947847a18f31305e52743de801a2f186cae52` |

Each native reader ran `article FILE --text` in a fresh process with a 30-second timeout. Trafilatura 2.4.0 ran in CPython 3.12.14 with comments disabled. All readers received the same UTF-8 HTML. The test covers saved article text only.

WCXB counts lowercase words with multiplicity. It computes precision, recall, and F1 per page and averages each separately over all 150 pages. Word order does not affect these scores. Exact matches require the same case-sensitive token sequence. The secondary [four-token score](../articles/README.md#scoring) takes the harmonic mean of average precision and average recall. It omits empty predictions from average precision.

| Reader | Four-token F1 | Required snippets found | Unwanted snippets found |
| --- | ---: | ---: | ---: |
| Both Spider builds | 0.9549 | 92.78% | 5.17% |
| Trafilatura 2.4.0 | 0.9609 | 94.67% | 5.78% |

The sample has 596 required and 479 unwanted snippets. The rates average each page's fraction of matching snippets. Lower is better for unwanted snippets.

## Verify the saved comparison

Run from the repository root with Python 3.12. The verifier uses only the standard library.

```sh
python3 -I -B benchmarks/wcxb/run.py --verify
```

The verifier checks the [manifest](manifest.json) and [results](results.json) hashes, versions, reader identities, page order, reference lengths, and status consistency. It recomputes both F1 measures, snippet rates, and paired intervals from the page counts. Each reader's `rows` follow `ids` in the report. The `columns` array identifies the counts, status, and output hash. A rerun checks whether the executables reproduce the recorded output.

## Replay a release binary

Use Git and Python 3.12. Replace `./spider` with a trusted executable. The download uses the pinned upstream repository. The replay needs neither Trafilatura nor the earlier corpora.

```sh
work=$(mktemp -d)
git init -q --bare "$work/wcxb"
git -C "$work/wcxb" fetch --depth 1 https://github.com/Murrough-Foley/web-content-extraction-benchmark.git c039d5ee9f5a3a984a0e167e63aacd04e76e78a9
python3 -I -B benchmarks/wcxb/run.py --wcxb "$work/wcxb" --replay ./spider
```

The runner verifies the selected files, then compares the status and raw UTF-8 output SHA-256 of every page with the candidate. A mismatch reports the affected IDs and returns a failure.

## Rerun all three readers

Keep `work` from the previous step. Put a trusted candidate executable at `./spider` and the earlier one at `./spider-0.13.0`. The runner checks package versions before measuring and writes only to a new file.

```sh
python3.12 -m venv "$work/env"
py="$work/env/bin/python"
"$py" -m pip install -r benchmarks/articles/requirements.txt
"$py" -I -B benchmarks/wcxb/run.py --measure --wcxb "$work/wcxb" \
  --candidate ./spider --previous ./spider-0.13.0 --output "$work/results.json"
python3 -I -B benchmarks/wcxb/run.py --verify --output "$work/results.json"
```

Use `--frozen` with `--measure` or `--verify --output` to require both original executable hashes. Other builds can differ even when every output matches. The [protocol](PROTOCOL.md) explains the sampling rules, attribution, and full overlap audit.
