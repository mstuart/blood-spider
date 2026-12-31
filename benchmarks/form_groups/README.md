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

## Check form owners and named regions

[The form and region fixtures](landmarks.py) pair a shipping address and a billing address in five layouts. The first four use `form`, `role="form"`, `role="region"` and named `section` elements. The fifth uses an input's `form` attribute to select a different form from the one that contains it. Every input has a stable ID, a "Postal code" label, an inner group called "Location" and a separate output that agrees with its value. The ten rows change order after recording.

```sh
python3 -I -B benchmarks/form_groups/landmarks.py ./spider --previous /path/to/spider-0.30.0
blood test --dev --engine native --frozen -k 'form scope drift'
```

The script checks 170 fields per mode under strict extraction and `--recover-at 75`. Five pages change values, spacing, generated IDs or unrelated markup. Eight pages change, remove or obscure the saved names. Four more change the explicit owner or make the reference invalid. On each of those four pages, only the two controls with explicit owners need review. The expected totals are 82 accepted updates and 88 withheld values.

Spider 0.30.0 accepted all 82 updates and also published all 88 values that needed review in each mode. The script reports binary digests and individual failures. It also checks the new reader against the previous binary's original snapshot and memory made from two approved snapshots. These are synthetic development cases. Some represent ambiguous evidence, so a published value can violate the review rule even when the number itself is correct.

Spider 0.31 reproduced the same failures. Spider 0.32 accepted all 82 valid updates and withheld all 88 review cases per mode. The results held for new recordings, upgraded snapshots and approved memories from both earlier versions. Two forms with the same name still need independent evidence such as a stable row key.
