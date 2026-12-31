# Check named controls under fieldset legends

[The local fixture generator](run.py) records four synthetic shipping address forms. Every input has an unchanged ID and name. The individual name comes from an explicit label, an enclosing label, an `aria-label` or an `aria-labelledby` reference. Each input has a separate matching output as a witness. Every changed page reverses row order.

Five positive controls change the postal code, label formatting, nonbreaking whitespace, another fieldset or an outer group. Eight negative controls change the group to billing, change the group while keeping the exact old value, remove the legend, hide it, duplicate it, exceed its length bound, insert an unnamed inner fieldset or move the control beyond the search depth. A missing or ambiguous saved group calls for review even if the new postal code could be valid.

Run from the repository root. Supply the prior binary to test its original snapshots and compare results. The script exits nonzero for any unexpected value or omission from the current reader, including when it reads the earlier binary's snapshots.

```sh
python3 -I -B benchmarks/form_groups/run.py ./spider --previous /path/to/previous/spider
blood test --dev --engine native --frozen -k 'fieldset drift'
```

The counts describe these synthetic development examples only. Each mode processes 20 valid updates and 32 cases requiring review. They share HTML and form labels across cases.

The results were identical under strict extraction and `--recover-at 75`. Counts below are per mode. The memory check loads two layouts saved and approved by Spider 0.27.0.

| Reader and saved layout | Valid updates accepted | Review cases withheld | Review cases published |
| --- | ---: | ---: | ---: |
| Spider 0.27.0 | 20 | 0 | 32 |
| Group checks with a new snapshot | 20 | 32 | 0 |
| Group checks with the 0.27.0 snapshot | 20 | 32 | 0 |
| Group checks with 0.27.0 memory | 20 | 32 | 0 |

## Check groups named with ARIA

[The ARIA fixture generator](aria.py) uses four more forms. It combines `role="group"` and `role="radiogroup"` with a direct `aria-label` or a heading named by `aria-labelledby`. Each form has an unchanged inner container ID, a control labeled “Postal code” and an independent matching output. The updated fixtures reverse the rows.

```sh
python3 -I -B benchmarks/form_groups/aria.py ./spider --previous /path/to/spider-0.28.0
blood test --dev --engine native --frozen -k 'ARIA group drift'
```

Each mode checks 20 valid updates and 56 cases requiring review. The updates change a value, whitespace, a heading ID, an outer group or a sibling. The review cases change the group to billing, change the role or lose the saved name. Some leave a matching direct label alongside an invalid or conflicting reference. A reference to a hidden, duplicated or missing heading cannot confirm the original name.

The counts below are per mode on these synthetic development fixtures. The comparison includes Spider 0.28.0 snapshots and a memory file made from two approved 0.28.0 snapshots.

| Reader and saved layout | Valid updates accepted | Review cases withheld | Review cases published |
| --- | ---: | ---: | ---: |
| Spider 0.28.0 | 20 | 0 | 56 |
| ARIA checks with a new snapshot | 20 | 56 | 0 |
| ARIA checks with a 0.28.0 snapshot | 20 | 56 | 0 |
| ARIA checks with 0.28.0 memory | 20 | 56 | 0 |

Strict extraction and `--recover-at 75` gave the same counts. The fieldset fixtures above still accepted 20 updates and withheld all 32 review cases in each mode.
