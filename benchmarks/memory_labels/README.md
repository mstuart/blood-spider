# When a label disappears and comes back

A saved layout identifies **Total** by its label. A newer approved layout omits the label. What happens if the field later says **Tax**? All [29 synthetic probes](run.py) use the value `4`, so parsing the number alone cannot tell you whether the field is correct.

## What changed in 0.60

With `--recover-at 75`, Spider 0.60 returned the same 18 valid fields as 0.59 and withheld all 9 wrong fields. The [three-version replay](results-0.60.json) reproduced every status in the [original 0.59 comparison](results.json).

Three probes explain the difference. Both saved selectors, `.price` and `.total`, stopped matching. The replacement kept `data-field=due`, but its preceding text or accessible name changed to **Tax**, or its fieldset legend changed from **Shipping** to **Billing**. Spider 0.59 proposed each value by default and returned it at 75. Spider 0.60 reported `drift` in both modes. Look for `retired-wrong` in the replay to inspect those three cases.

| Reader | Correct returns / 20 | Wrong returns / 9 | Valid fields withheld | Wrong fields withheld |
| --- | ---: | ---: | ---: | ---: |
| lxml 6.1.1, latest class | 10 | 3 | 10 | 6 |
| Spider 0.58, default | 10 | 3 | 10 | 6 |
| Spider 0.59, default | 9 | 0 | 11 | 9 |
| Spider 0.60, default | 9 | 0 | 11 | 9 |
| Spider 0.58, recovery at 75 | 20 | 9 | 0 | 0 |
| Spider 0.59, recovery at 75 | 18 | 3 | 2 | 6 |
| Spider 0.60, recovery at 75 | 18 | 0 | 2 | 9 |

The two valid fields withheld at 75 both track the price of a rotating offer. The product name changed from **Maple desk** to **Oak chair**. If you want the current offer regardless of product, review these changes before treating the field as missing.

## How to read the results

Spider 0.58 recorded and approved the layouts. Each executable read those same memory files. Only values in `data` count as returns. A `candidate` still needs review. The lxml control looks up the class in the latest layout without any memory or recovery logic.

The probes cover approved alternatives, missing labels, changed labels, and product changes. Choose a threshold on your own reviewed pages. See [how Spider resolves disagreements](../../docs/memory.md#how-spider-resolves-disagreements).

## Reproduce the comparison

From the repository root, check both reports offline with Python 3.12. These checks use only the standard library.

```sh
d=benchmarks/memory_labels
python3 -IBS "$d/test.py"
python3 -IBS "$d/run.py" --verify
```

For a fresh run, use Python with lxml 6.1.1 and replace the paths with trusted executables in version order. Omit the last executable to repeat the original comparison. Use a separate output file to keep both archives intact.

```sh
python3 -IB "$d/run.py" /path/to/spider-0.58 /path/to/spider-0.59 /path/to/spider-0.60 --output benchmarks/local-labels.json
python3 -IBS "$d/run.py" --verify --output benchmarks/local-labels.json
```

The runner prints the reader columns and counts. It checks the reported versions before extraction and compares each status with the expected result. Offline verification also checks the recorded binary hashes for the two bundled reports. Your own builds can have different hashes.
