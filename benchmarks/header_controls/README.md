# Can a reordered table pass verification?

A library lists 13 available copies at Central and 23 at Shore. The branch names and column labels can be plain text, sort buttons or links. If the site swaps **Available** with **On loan**, a positional rule still finds two integers. The rule now reports 73 and 83. Swapping the branches instead puts the right values under the wrong names.

[Check a sortable table](../../docs/adaptive.md#check-a-sortable-table) before approving a new layout. A `drift` result withholds the field. Use the visible labels to verify a replacement rule.

## What changed in 0.52?

[The report](results.json) covers five synthetic layouts with unchanged and reordered versions. Each page has two rows. We check one baseline and two learned memories, built in opposite orders. Each runs with strict verification and with `--recover-at 75`. The 120 field decisions reuse the same ten pages.

| Reader and approvals | Correct `ok` | Wrong `ok` | Correct recovery | Wrong recovery | Withheld |
| --- | ---: | ---: | ---: | ---: | ---: |
| 0.51, original | 60 | 36 | 2 | 0 | 22 |
| 0.52, new | 60 | 0 | 6 | 0 | 54 |
| 0.52, original 0.51 files | 60 | 0 | 6 | 0 | 54 |

All 60 unchanged checks passed. Spider withheld 32 more results and recovered four more correctly on reordered pages. For example, on a column swap with sort buttons, strict verification returned `drift`. Recovery from the baseline returned 13 and 23. Both learned memories still withheld those fields.

A fixed-position lxml rule returned 10 correct and 10 wrong values. An lxml rule written specifically for these branch and column names returned all 20 correctly. Each lxml rule runs once per page. If your labels are stable, reading both headers by name can give better coverage than automatic recovery. The generated pages have unique labels and no merged cells.

## Use the branch as the key

If a branch changes rows, its stock should follow the branch. A slot ID describes a position. An approval for the old occupant of slot 1 cannot authorize the new occupant. The named lxml rule above gets the branch identities as part of its input.

The [second comparison](named52.json) gives Spider the branch name as its key. Here is the full schema.

```json
{
  "rows": "tbody tr",
  "key": "branch",
  "fields": [
    { "name": "branch", "css": "th[scope=row]" },
    { "name": "available", "css": "td:nth-child(2)", "type": "integer" }
  ]
}
```

With a baseline and `--recover-at 75`, 0.52 verified 14 counts and recovered the other six. That matches all 20 named lxml answers. Strict verification and both memory orders each returned the 14 verified values and withheld the other six. No policy returned a wrong count. Both comparisons reuse the same ten pages and the same lxml observations.

Use this approach only if the names are stable and unique. With a recycled key, pause to review the record before assigning a count to a different branch.

```sh
d=benchmarks/header_controls
python3 -IBS "$d/named.py" --spider ./spider > /tmp/named.json
python3 -IBS "$d/named.py" --verify /tmp/named.json
python3 -IBS "$d/test_named.py"
```

## Repeat the comparison

Run from the repository root. Live measurement needs Python 3.11 or later, lxml (6.1.1 in the saved run) and the two CLIs. The runner creates approvals in a temporary directory and reads them with the same and newer binaries.

```sh
d=benchmarks/header_controls
python3 -IB "$d/run.py" --previous ../spider-0.51 --spider ./spider > /tmp/headers.json
python3 -IBS "$d/run.py" --verify /tmp/headers.json
```

To check the saved observations, fixture digest and totals without running either reader, use only the Python standard library.

```sh
python3 -IBS benchmarks/header_controls/test.py
python3 -IBS benchmarks/header_controls/run.py --verify
```
