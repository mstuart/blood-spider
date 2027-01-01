# Check a page against several approved layouts

Use `spider learn` when a site alternates between layouts or mixes them on the same page. Approve a set of [recorded snapshots](pages/guide.md#review-a-change) for the same rows. Spider checks the newest layout first and uses the others to find moved fields or flag conflicting matches. You can review proposed values before allowing recovery.

## Try a page with two layouts

Run the commands from the repository root with Spider 0.44. The [example pages](../examples/memory/changed.html) contain the same two products. The first layout marks a price with `data-field="due"`. The second uses `itemprop="price"` and reverses the row order.

### 1. Record and review the layouts

Use a separate schema for each layout. Check that each snapshot captures the current price for the right product. A valid number can still be a list price or a tax amount.

```sh
dir=$(mktemp -d)
./spider record examples/memory/first.html --schema examples/memory/first.json --output "$dir/first.json"
./spider record examples/memory/second.html --schema examples/memory/second.json --output "$dir/second.json"
./spider replay "$dir/first.json"
./spider replay "$dir/second.json"
```

Expect prices of 12 for A and 17 for B in the first recording, then 18 for B and 13 for A in the second.

### 2. Approve the snapshots

List the snapshots oldest first. The final snapshot supplies the current contract. The memory file embeds every page, schema, and expected row. Protect it like the original HTML, which may contain private data.

```sh
./spider learn "$dir/first.json" "$dir/second.json" --approve --output "$dir/layouts.json"
```

Spider reruns each extraction when learning and loading the file. The results must reproduce the saved checks, including values and fingerprints. This checks consistency. Anyone who can replace the file can supply different examples, so use memory from a trusted source.

### 3. Review a proposed change

The changed page keeps the second layout for B. A returns to its earlier markup with a new CSS class. Neither saved price selector finds A.

```sh
./spider extract examples/memory/changed.html --memory "$dir/layouts.json"
```

Expect exit code `1`. The JSON array follows the current page order.

| Row | `data.price` | `checks[1].status` | What to check                                                                                                    |
| --- | ------------ | ------------------ | ---------------------------------------------------------------------------------------------------------------- |
| A   | `null`       | `candidate`        | Snapshot 1 identifies the element by `data-field="due"`. Its current value is `"14"` and its confidence is `88`. |
| B   | `19`         | `ok`               | The latest selector and identity still match.                                                                    |

Read `checks[1].detail` for the supporting snapshot numbers, counted from 1 in approval order. For A, Spider suggests the selector `[data-field=due]`. Confirm that the element still represents the price.

### 4. Allow recovery for one run

```sh
./spider extract examples/memory/changed.html --memory "$dir/layouts.json" --recover-at 88
```

Expect exit code `0`. A now exports the number `14` with status `recovered`. Raising the threshold to `89` leaves the proposal under review. Use JSON or JSONL to keep the evidence in the export.

## Check an archive against the same layouts

Use `batch extract --memory` when the same site switches between approved templates. The command validates the layouts once. Each frame uses the same approvals. A successful match never becomes a new approval.

From the example above, keep the shell variable `dir` and run the following command.

```sh
python3 - <<'PY' | ./spider batch extract --memory "$dir/layouts.json" --recover-at 88
from pathlib import Path
import json

for name in ("second", "changed"):
    page = Path(f"examples/memory/{name}.html").read_text(encoding="utf-8")
    print(json.dumps(page))
PY
```

Look for product A in the second reply. The price is 14 and the field status is `recovered`. Omit `--recover-at 88` to review candidates first. The compact response withholds their values. For details about a particular page, run `extract` on it with the same memory file.

## Check the text inside a matched element

A selector can keep matching while the meaning of its contents changes. Suppose you recorded `<b class="fare">42</b>` and the page now contains `<b class="fare"><del>42</del></b><em>54</em>`. The old selector still points to the fare wrapper, but it would read a deleted price.

A page can also cross out a price with `<span style="text-decoration: red line-through">42</span>`. The order of the color and the line style doesn’t matter. If the baseline expected an active price, the check returns `drift` and exports `null`. It won’t substitute the adjacent `54` on proximity alone.

When you check a previously active text field, Spider withholds the value if a descendant contributes nonblank inactive text. It also does this when the original wrapper already mixed active and inactive text. Review the field and narrow the selector to the current value. Spider also checks the text used to corroborate a value and optional fields that were absent from a recorded row. It ignores hidden nodes that contain only whitespace, including nonbreaking spaces. Explicit attribute reads and intentionally selected inactive targets keep their existing behavior.

This check reads the markup. It cannot evaluate an external stylesheet. For pages that hide old content through JavaScript or CSS, [inspect the rendered page](browser.md) before choosing a selector.

## How Spider resolves disagreements

Spider aligns rows by key and checks each field independently. A direct match against the latest snapshot can pass without recovery. Older selectors and saved identities can still block it. If two layouts point to different elements, Spider reports `conflict` even when both elements contain the same value. A selector with multiple hits or a repeated matching identity requires review.

Spider checks [row headers](adaptive.md#detect-a-recycled-row-key) across the approved layouts. If a heading belonged to only one key, seeing it under another key blocks that row's non-key fields. Approving the same heading under several keys makes it ambiguous. For a single unkeyed row with recorded headings, any approved heading can match.

For a [table column](adaptive.md#follow-a-table-column), Spider checks the heading saved with each selector that still matches. For example, suppose you approve a table with **Stock** in the second column, then a layout without headings. If the second column now says **Orders**, Spider withholds the stock value by default. [Opt in to column recovery](#recover-a-moved-column) if the same headings changed order. A missing or ambiguous heading also triggers review, even with `--recover-at 75`. If no layout recorded a heading, the ordinary field checks apply.

When a saved selector still matches a [cell in an ARIA grid](adaptive.md#detect-a-recycled-aria-grid-cell), Spider checks the heading recorded for that selector. If the heading changed or disappeared, Spider withholds the value even when every selector points to the same cell.

For an identity-based replacement, Spider looks for a unique [saved identity](adaptive.md#how-spider-checks-identity) within the same row. Every surviving selector and identity must point to the same element. Saved labels, column headings, accessible references, [fieldset legends](adaptive.md#check-a-form-field-against-its-label), [ARIA groups](adaptive.md#check-a-named-aria-group) and [form and region names](adaptive.md#check-which-form-owns-a-control) must still agree where present. Spider derives missing evidence from the trusted HTML in an older memory file. It rejects a stored group name that contradicts that HTML. A configured witness must select the proposed node uniquely. An invalid value or a missing projected attribute cannot pass.

For identity matches, Spider uses the strongest matching structural score, capped at 95. Earlier field values and the number of supporting snapshots do not raise the score. Any threshold from 75 through 100 is valid. A threshold above 95 keeps all proposed replacements under review. For single-snapshot checks that allow additional label-based recovery, see [review a moved field](adaptive.md).

### When every selector has disappeared

If only a saved identity marker still matches, Spider checks earlier labels against the proposed field before it can recover a value. For example, a saved **Total** label can block a proposal for **Tax** even if a later layout had no label. The earlier field must have the same element type, parent type and context as the candidate.

At `--recover-at 75`, [29 targeted checks](../benchmarks/memory_labels/README.md) returned 18 of 20 valid fields and none of nine wrong fields. Spider 0.59 let through three wrong fields at the same threshold. The two valid fields left for review both changed product names. Test your own examples before enabling automatic recovery.

### A label disappears and comes back

Suppose a price first appears beside **Total** and you approve a layout with no label. If the same selector now points to **Tax**, Spider withholds the value. A missing label in the newer layout gives no evidence that **Tax** means the same thing as **Total**.

Spider checks earlier labels on a surviving selector when the tag, parent, context and saved classes still agree. It compares preceding text, accessible names and group legends separately. An approved alternative can confirm a name, but a previous label cannot override a conflict in the latest layout. Labels alone never authorize a recovered value.

Inspect a candidate before lowering the recovery threshold. In 0.59, a field that moved beyond every recorded selector can still match a stable identity despite a different earlier label. A changing product name can also look like a changed label. For a rotating catalog, keep a stable product identifier and check the [recorded product](adaptive.md#catch-a-price-from-a-different-product).

## Recover a moved column

Suppose **Orders** and **Stock** switch places. With `--recover-at 75`, Spider can follow **Stock** to its new position in the same keyed row. The field has status `recovered` and confidence `75`. Check its value and the supporting snapshot in `checks` before relying on the result. The default and thresholds of 76 or higher leave the moved value as `null` with status `drift`.

Spider allows this recovery only under these conditions.

- Approve at least one layout with a single row of unique headings in `thead` and one with no header row. Either approval order works. Every headed layout must agree on the field's heading.
- Keep all selected rows in one rectangular table. Use `td` cells in `tbody` with no spans or explicit `headers`. The current page must have the same width and the same set of unique headings as each headed layout.
- Use the same positional selector in every recording, either CSS `td:nth-child(2)` or XPath `./td[2]` for the second column. Read cell text without a witness. The saved cells, the current positional hit and the replacement must have no other identifying evidence, including classes, identity markers or product identifiers.
- The current row must contain exactly one eligible cell under the saved heading. Spider applies the [single-snapshot column checks](adaptive.md#follow-a-table-column), including visibility and field type.

The [offline comparison](../benchmarks/memory_columns.md) checks both approval orders across every permutation of four numeric columns.

## Maintain a memory file

- Approve 2 to 8 version 2 snapshots with distinct HTML. Keep the same row selector, key definition, and set of keys. A single row can omit the key. Spider never recovers a key.
- Keep field names and order, types, projected attributes, witnesses, and required flags consistent. Non-key selectors can change between CSS and XPath.
- To add or remove a layout, rerun `learn` with the complete reviewed set and a new destination. Test the new file before replacing the old one. Extraction never updates memory or promotes a recovered value.
- Keep both the combined input files and the encoded memory within 16 MiB. Spider allows 16,384 saved field observations across all snapshots. On the current page, the sum of row descendant counts multiplied by the field count and snapshot count must fit within 2,000,000. Narrow the row selector or reduce the number of fields or layouts if you reach this limit.

A missing or changed key set on the current page exits with `1` before Spider writes rows. A malformed file, incompatible history, exceeded limit, or invalid option exits with `2`. Spider validates memory before fetching the input URL. It never opens files or fetches addresses from a memory file.

## Use the Blood API

Pass only reviewed snapshots to `learn_memory`. Store its returned JSON in your application and reuse the validated `Memory` across pages.

| Function                                                  | Result                                                                                                              |
| --------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------- |
| `learn_memory(approved: [Snapshot])`                      | Returns the serialized memory as `str` or fails with `MemoryError`.                                                 |
| `read_memory(text: str)`                                  | Validates and compiles the approved layouts. Returns `Memory` or fails with `MemoryError`.                          |
| `memory_contract(memory: Memory)`                         | Returns the latest `Contract` for use with `export_rows`.                                                           |
| `extract_memory(html: str, memory: Memory, minimum: u64)` | Returns `Vec<Row>` or fails with `ExtractError`. Use `0` for strict checks or `75` through `100` to allow recovery. |

Check each finding's status before consuming its raw value. [Typed exports](pages/api.md#exit-codes-and-output) withhold unverified proposals. A recovered finding can appear in the typed export, but `verified` still rejects it as training data.
