# Check the ten changed article results

One more article improved in 0.70. The other 294 outputs matched 0.69. From the repository root, run `python3 -IBS benchmarks/reader70.py wcxb` to check the [0.70 results](../regions/READERS70.md#what-changed-on-earlier-tests). The study below records the earlier changes.

Spider 0.23 returned text for six previously empty articles and recovered more of four partial stories. Word F1 improved on all ten. The other 285 outputs and statuses matched the [first comparison](RESULTS.md).

We used failures from that comparison to develop the fixes. **These scores measure changes on known pages.** Trafilatura 2.4 led on the first run, with mean word F1 of 0.9442. A comparison on new sites would require another independent sample.

| Reader | Mean word F1 | Precision | Recall | Exact | Empty | Unwanted snippets included |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Spider 0.22 | 0.9287 | 0.9328 | 0.9477 | 57 | 6 | 5.37% |
| Spider 0.23 | 0.9605 | 0.9521 | 0.9800 | 57 | 0 | 5.99% |

The reader also returned more text outside the reference. The fraction of unwanted snippets rose on three pages. Check the start and end of the extracted text if your application needs clean boundaries. On page 4715, the reader still missed 57 reference words and returned 55 extra words.

## Compare each changed page

These IDs refer to the WCXB development split. Extra and missing words count repetitions. See the [scoring rules and dataset attribution](README.md).

| Page | Word F1 in 0.22 | Word F1 in 0.23 | Extra words in 0.23 | Missing words in 0.23 |
| --- | ---: | ---: | ---: | ---: |
| 0030 | 0 | 0.9949 | 61 | 0 |
| 0150 | 0.0501 | 0.9880 | 20 | 55 |
| 0155 | 0 | 0.9428 | 108 | 170 |
| 0208 | 0.0583 | 0.9828 | 42 | 0 |
| 0359 | 0 | 0.9993 | 0 | 4 |
| 0406 | 0.1202 | 0.9853 | 37 | 12 |
| 4416 | 0 | 0.9617 | 148 | 5 |
| 4459 | 0 | 0.9990 | 0 | 5 |
| 4715 | 0 | 0.7676 | 55 | 57 |
| 4823 | 0.0026 | 0.9858 | 2 | 216 |

## Verify the measurements

From the repository root, run the offline check. It verifies the original results, applies the [saved changes](development.json) and recalculates the scores.

```sh
python3 -I -B benchmarks/prospective/development.py --verify
```

To compare the actual outputs, use Python 3.12 and Git. Replace `./spider` with the path to the executable if needed.

```sh
work=$(mktemp -d)
git init -q --bare "$work/wcxb"
git -C "$work/wcxb" fetch --depth 1 https://github.com/Murrough-Foley/web-content-extraction-benchmark.git c039d5ee9f5a3a984a0e167e63aacd04e76e78a9
python3 -IBS benchmarks/reader70.py wcxb --spider ./spider --data "$work/wcxb"
```

The replay compares all 295 statuses, counts and output digests. For the original 0.23 comparison, use the earlier executable. To report changes relative to 0.22 without updating the archive, replace `--replay` with `--diagnose` in this command.

```sh
python3 -I -B benchmarks/prospective/development.py --replay ./spider-0.23 --wcxb "$work/wcxb"
```
