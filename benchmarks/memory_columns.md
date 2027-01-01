# Check a saved heading after approving a headerless table

The [memory comparison](memory_columns.py) reuses the [four-column table fixture](columns.py). First, record list price, discount, tax, and shipping in that order. Approve a second layout with different values and no headings. Both layouts use the same two CSS selectors and two XPath selectors. The cells have no identity markers.

The comparison tests all 24 permutations of the four columns in both approval orders. Each page changes every number and reverses the three keyed rows. Of the 288 values, 72 stay in the expected position. The other 216 positions contain a valid number from a different column.

## Reproduce the comparison

From the repository root, check the default, `--recover-at 75` and `--recover-at 76`. The script uses `batch extract --memory` and checks keys, row order, field statuses, output values, and exit codes. A separate control requires all 12 updates to pass in each mode when neither approved page has headings and the column order stays the same.

```sh
python3 -IBS benchmarks/memory_columns.py ./spider --check
```

Use `--previous` to have Spider 0.42.0 write the memory files and run both readers on the same files. Add `--peers` in an environment with Scrapling 0.5.4 and lxml 6.2.1. All HTML and selector storage stay local.

```sh
python3 -IB benchmarks/memory_columns.py ./spider --previous ./spider-0.42.0 --peers --check
```

## Interpret the counts

For each approval order, the regression check requires these counts. The 72 fields that stay in place must have status `ok`. Spider must flag each of the other 216 fields as `drift` or [recover it by heading](../docs/memory.md#recover-a-moved-column), depending on the threshold.

| Mode | Correct | Wrong | Withheld | Status of each moved field |
| --- | ---: | ---: | ---: | --- |
| Default | 72 | 0 | 216 | `drift` |
| `--recover-at 75` | 288 | 0 | 0 | `recovered` |
| `--recover-at 76` | 72 | 0 | 216 | `drift` |

When the headerless recording came last, Spider 0.40.0 returned 72 correct and 216 wrong values in the default mode and at 75. Spider 0.41.0 and 0.42.0 kept all 72 valid updates and withheld the 216 moved fields as `drift` in both modes.

Scrapling 0.5.4 returned 72 correct and 216 wrong values. The comparison stores the original table with headings and uses the same positional CSS and XPath selectors with adaptive lookup. All selectors still match. A custom lxml 6.2.1 reader returned all 288 correctly by finding each original heading on the new page and looking up the cell at that position. This reader assumes the same four unique headings on every test page. The comparison measures these strategies on one table design.
