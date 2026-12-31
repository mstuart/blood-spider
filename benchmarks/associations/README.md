# Check whether a price still belongs to its label

A price selector can keep returning an integer after a site swaps adult and child fares. These [generated fixtures](fixtures.py) test whether Spider publishes the right amount for the requested route and label, or leaves it for review.

## Compare the results

With `--recover-at 75`, Spider 0.15.0 published all 222 valid prices and withheld the other 72. Strict mode withheld 147 valid prices after column moves and changes to label IDs. These counts describe the generated pages only.

| Reader | Correct | Wrong | Withheld | Valid prices withheld |
| --- | ---: | ---: | ---: | ---: |
| Spider 0.14.0, strict | 75 | 210 | 9 | 3 |
| Spider 0.14.0, recovery at 75 | 75 | 210 | 9 | 3 |
| Spider 0.15.0, strict | 75 | 0 | 219 | 147 |
| Spider 0.15.0, recovery at 75 | 222 | 0 | 72 | 0 |
| Custom ElementTree reader | 222 | 0 | 72 | 0 |

Of the 210 wrong publications on 0.14.0, 144 came from reading the wrong column. Another 66 supplied a price without a valid association. Spider 0.15.0 kept nine usable cells in rows with one missing heading. With recovery enabled, it also kept three prices whose label IDs changed while the accessible name stayed the same.

The [results](results.json) identify 0.14.0 as `old` and 0.15.0 as `current`, with separate SHA-256 digests.

## What counts as an error

The 32 cases cover three routes and 294 field checks per reader. The source records supply 222 valid prices. The other 72 checks require a `null` because the requested name changed or the explicit association is missing or ambiguous.

- **Correct** means the exported integer matches the expected amount for that route and field.
- **Wrong** includes both a different integer and any amount published without the required association. The report tracks the second group as `wrong_unavailable`.
- **Withheld** means the exported field is `null`. The subset `withheld_valid` counts prices a reviewer could have used.

The table has two groups, Adult and Child, each with Fare and Tax. Each cell's `headers` attribute points to a row heading, a column group, and a column. The test covers all eight layouts that keep each pair of columns together, once with stable IDs and once with regenerated IDs. It alternates positional CSS and XPath fields. Other cases rename groups, break one reference, duplicate IDs, give two cells the same heading, or remove explicit references.

The accessible-name tests select `b.amount` and use `[aria-labelledby]` as a witness. Both can select the same number when the text behind two unchanged IDs changes from Adult Fare to Child Tax. Other cases reverse or repeat tokens, remove or duplicate a source, or regenerate the IDs. Both suites include unchanged pages and legitimate price updates with reversed route order.

Each Spider version records and reads its own [baseline](../../docs/adaptive.md) in strict mode and with `--recover-at 75`. The runner also checks that reading the 0.14 recordings with 0.15 produces the same outputs as recording with 0.15. The runner scores exported `data` values by route key. It ignores suggested values that require review.

The structured comparison uses Python's ElementTree and exact names. It follows ID references and accepts a unique match for each field. This reader knows the fixture's markup and field names in advance. It demonstrates what a custom extractor can do on these pages. It doesn't implement general HTML parsing or accessible-name computation.

## Repeat the checks

Run the tests and verify the [archived results](results.json) offline from the repository root with Python 3.12.

```sh
python3 -I -B benchmarks/associations/test.py
python3 -I -B benchmarks/associations/run.py --verify
```

To check a local build in CI, run the candidate alone. It records fresh baselines and reads all 32 cases in both modes. The check compares each published value and the summary counts with the archived `current` results. It ignores the supplied binary's version and SHA-256 digest. Any difference in output, including newly recovered prices, requires review.

```sh
python3 -I -B benchmarks/associations/run.py --check ./spider
```

To compare builds, set `OLD` to a trusted Spider 0.14.0 executable and [build the new version](../../docs/pages/start.md#build-the-cli) as `./spider`. The runner creates local HTML files and makes no network requests.

```sh
report=$(mktemp)
python3 -I -B benchmarks/associations/run.py --baseline "$OLD" --spider ./spider > "$report"
python3 -I -B benchmarks/associations/run.py --verify "$report"
```

In each result array, routes appear in harbor, central, and airport order. Within a table row the fields are adult fare, adult tax, child fare, and child tax. The verifier regenerates the fixtures and answer key, reruns the structured comparison, and recomputes every count from the archived outputs.
