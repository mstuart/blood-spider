# Check a saved heading after approving a headerless table

The [memory comparison](memory_columns.py) reuses the [four-column table fixture](columns.py). First, record list price, discount, tax, and shipping in that order. Approve a second layout with different values and no headings. Both layouts use the same two CSS selectors and two XPath selectors. The cells have no identity markers.

The comparison tests all 24 orders of the four columns. Each page changes every number and reverses the three keyed rows. Of the 288 values, 72 stay in the expected position. The other 216 positions contain a valid number from a different column.

## Reproduce the comparison

From the repository root, check both the default and `--recover-at 75` modes. The script uses `batch extract --memory` and checks keys, row order, field statuses, output values, and exit codes. A separate control requires all 12 updates to pass in each mode when neither approved page has headings and the column order stays the same.

```sh
python3 -IBS benchmarks/memory_columns.py ./spider --check
```

To use a memory file written by Spider 0.40.0 with both binaries, supply its path with `--previous`. Add `--peers` in an environment with Scrapling 0.5.4 and lxml 6.2.1. All HTML and selector storage stay local.

```sh
python3 -IB benchmarks/memory_columns.py ./spider --previous ./spider-0.40.0 --peers --check
```

## Interpret the counts

On these synthetic pages, Spider 0.40.0 returned 72 correct and 216 wrong values in each mode. Spider 0.41.0 kept all 72 valid updates and withheld the 216 moved fields as `drift` in both modes. Neither mode returned a wrong value. A saved heading can block a positional match in [approved memory](../docs/memory.md#how-spider-resolves-disagreements). Single-snapshot [column recovery](../docs/adaptive.md#follow-a-table-column) uses different rules.

Scrapling 0.5.4 returned 72 correct and 216 wrong values. The comparison stores the original table with headings and uses the same positional CSS and XPath selectors with adaptive lookup. All selectors still match. A custom lxml 6.2.1 reader returned all 288 correctly by finding each original heading on the new page and looking up the cell at that position. This reader assumes the same four unique headings on every test page. The comparison measures these strategies on one table design.
