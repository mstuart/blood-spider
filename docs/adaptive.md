# Review a moved field

Use a [baseline](pages/guide.md#review-a-change) to check whether a selector still finds the right field. A page can keep the old price in a crossed-out label while moving the current price to a new element. Spider uses the element's identity to locate the field, even when its value changes.

## Try a price change

From the repository root, create a temporary fixture and record a page with a stable test ID.

```sh
dir=$(mktemp -d)
printf '%s\n' '{"rows":"article","fields":[{"name":"price","css":".price","type":"number"}]}' > "$dir/schema.json"
printf '%s\n' '<article><b class="price" data-testid="due">29</b></article>' > "$dir/before.html"
printf '%s\n' '<article><b>29</b><div><em data-testid="due">31</em></div></article>' > "$dir/after.html"
./spider record "$dir/before.html" --schema "$dir/schema.json" --output "$dir/saved.json"
./spider extract "$dir/after.html" --baseline "$dir/saved.json"
```

The extraction exits with `1`. Check `checks[0]` for a `candidate` with value `"31"`, confidence `75`, and suggested selector `[data-testid=due]`. The exported `data.price` stays `null` while the suggestion awaits review.

To accept this replacement for one run, use the same files and opt into [automatic recovery](pages/guide.md#accept-a-replacement-automatically).

```sh
./spider extract "$dir/after.html" --baseline "$dir/saved.json" --recover-at 75
```

Expect exit code `0`, status `recovered`, and `data.price` of `31`. Raising the threshold to `76` keeps the suggestion under review. The saved file stays unchanged.

## When the selector still matches

A store might move the `price` class to a tax line. Try this with the schema and temporary directory above.

```sh
printf '%s\n' '<article>Balance <b class="price" data-testid="due">29</b></article>' > "$dir/before.html"
printf '%s\n' '<article>Tax <b class="price" data-testid="tax">3</b>Balance <em data-testid="due">32</em></article>' > "$dir/after.html"
./spider record "$dir/before.html" --schema "$dir/schema.json" --output "$dir/balance.json"
./spider extract "$dir/after.html" --baseline "$dir/balance.json"
./spider extract "$dir/after.html" --baseline "$dir/balance.json" --recover-at 75
```

The first extraction reports `drift`, leaves the price empty and exits with code `1`. The second exports `32` as `recovered`. The original selector now has a different label and a different identity. Only the new element has both the saved label and the saved test ID. If you remove "Tax" from the changed page, the evidence for overriding the selector disappears. Spider withholds the price even at 75.

## Follow a table column

A positional selector still returns a number when two numeric columns trade places. Use a `tr` as the row and a stable key on the row itself. In this example, the second cell changes from stock to orders.

```sh
dir=$(mktemp -d)
printf '%s\n' '{"rows":"tbody tr","key":"sku","fields":[{"name":"sku","css":":scope","attr":"data-sku"},{"name":"stock","css":"td:nth-child(2)","type":"integer"}]}' > "$dir/schema.json"
printf '%s\n' '<table><thead><tr><th>Orders</th><th>Stock</th></tr></thead><tbody><tr data-sku="a"><td>3</td><td>9</td></tr></tbody></table>' > "$dir/before.html"
printf '%s\n' '<table><thead><tr><th>Stock</th><th>Orders</th></tr></thead><tbody><tr data-sku="a"><td>8</td><td>4</td></tr></tbody></table>' > "$dir/after.html"
./spider record "$dir/before.html" --schema "$dir/schema.json" --output "$dir/saved.json"
./spider extract "$dir/after.html" --baseline "$dir/saved.json"
./spider extract "$dir/after.html" --baseline "$dir/saved.json" --recover-at 75
```

The first extraction reports `drift`, exports `null` and exits with code `1`. The second returns `8` as `recovered`. Spider looks for the saved tag under the unique **Stock** heading in the same row. An XPath such as `./td[2]` gets the same checks.

Check the saved field's `fingerprint.column` before relying on this behavior. For positional matching, Spider reads short, unique headers from a single first row of `th` cells. The data rows must have the same number of cells, with no spans. For a grouped table, use explicit header references. Spider also checks elements up to seven levels inside a cell. When locating a moved column by its heading, Spider skips text that includes a nested table or inactive markup. If the baseline lacks a usable header, ordinary matching still applies. If a saved header disappears or becomes ambiguous, Spider withholds the field.

### Check a sortable table

A heading can put its name inside a link or sort button, as in `<th><button>Stock</button></th>`. Spider can use that visible text to check a column. It can also use a linked row heading such as `<th scope="row"><a href="/branches/east">East</a></th>` to flag a different branch under the same saved row key.

To try the column change above on a sortable table, run these commands in the same shell.

```sh
sed 's|<th>Stock</th>|<th><button>Stock</button></th>|' "$dir/before.html" > "$dir/sort-before.html"
sed 's|<th>Stock</th>|<th><button>Stock</button></th>|' "$dir/after.html" > "$dir/sort-after.html"
./spider record "$dir/sort-before.html" --schema "$dir/schema.json" --output "$dir/sort.json"
./spider extract "$dir/sort-after.html" --baseline "$dir/sort.json"
```

Check for `drift` and a null stock value. Accepting the second cell would give you the order count, `4`. If you know each column name is unique, repeat the last command with `--recover-at 75` to look for the stock count under its saved name.

Spider needs a single direct link or button with short visible text. Multiple controls, text beside a control, hidden text or an overriding accessible name can leave a heading unusable. Check the recorded fingerprint before relying on it. Keep a stable row key even if the table has row headings.

### Check a table with grouped headers

When a table repeats a label such as **Fare** for different groups, use `headers` on every data cell in a row. Spider combines the referenced labels in the order listed on the cell.

```html
<table>
  <thead>
    <tr>
      <th id="adult" scope="colgroup" colspan="2">Adult</th>
    </tr>
    <tr>
      <th id="fare" scope="col">Fare</th>
      <th id="tax" scope="col">Tax</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td headers="adult fare">42</td>
      <td headers="adult tax">5</td>
    </tr>
  </tbody>
</table>
```

Use `tbody tr` for the row selector. Spider records `adult fare` for the first value and `adult tax` for the second. Each data cell needs one `scope="col"` header. It can also reference headers with `scope="colgroup"` and a row header with `scope="row"` in the current row. Spider ignores the row header when forming the column name. It reads up to four unique IDs per cell. References must resolve to visible, unambiguous headers in the same table. If two cells share a name, Spider discards both mappings. A broken reference disqualifies that cell. Other cells with unique, valid headers can still match.

### Catch a stock value under the wrong warehouse

A table can list **Stock** and **Orders** twice, once for East and once for West. The page may reuse the same IDs after swapping warehouses. If you don't control the markup, check the pair of names above each cell.

```html
<table>
  <thead>
    <tr>
      <th rowspan="2">Product</th>
      <th colspan="2">East</th>
      <th colspan="2">West</th>
    </tr>
    <tr>
      <th>Stock</th>
      <th>Orders</th>
      <th>Stock</th>
      <th>Orders</th>
    </tr>
  </thead>
  <tbody>
    <tr data-sku="A">
      <th scope="row">Pen</th>
      <td>30</td>
      <td>18</td>
      <td><b data-testid="slot4">7</b></td>
      <td>12</td>
    </tr>
  </tbody>
</table>
```

Select `tbody tr` and record the field `[data-testid=slot4]`. Its fingerprint includes `grouped_column` with the value `west | stock`. A price or count can change under the same pair. If the page moves East over that slot, the baseline and approved memory withhold the value, even if the number is still 7. Inspect the headings and approve a replacement selector after checking the original page.

Spider recognizes two rows of headings in one `thead` and a rectangular body. Each named group spans at least two columns. Only the first heading can span both rows. The lower headings must be unique within a group. Use short, visible text. A repeated group, a missing leaf or an ambiguous span prevents confirmation of a saved pair. If the original layout doesn't qualify, this check supplies no evidence. A group and column pair can block a match but cannot select a replacement on its own.

### Detect a recycled ARIA grid cell

A grid can reuse the same element for different columns. In this example, set `rows` to `[role=row][data-sku]` and select stock with `div:nth-child(2)`. Use the row's `data-sku` as the key.

```html
<div role="grid">
  <div role="row">
    <div role="columnheader">Orders</div>
    <div role="columnheader">Stock</div>
  </div>
  <div role="row" data-sku="A">
    <div role="gridcell">12</div>
    <div role="gridcell" data-testid="slot2">7</div>
  </div>
</div>
```

Check for `fingerprint.aria_column` with the value `stock` in the recording. A change from 7 to 8 can pass. If the second heading changes to **Orders**, Spider reports `drift` and withholds the value even if the test ID and number stay the same. The heading alone cannot authorize a replacement at `--recover-at 75`. Review the column order and update the selector.

This check covers rectangular `role="grid"` and `role="table"` containers built without a native table. Use direct rows or one level of `rowgroup`, a first row of short, distinct, visible `columnheader` labels and matching rows of `gridcell` or `cell` elements respectively. The first cell can be a `rowheader`. Spider checks the cell and up to seven levels inside it. Spans, hidden rows, externally owned cells and column indexes that disagree with source order prevent confirmation. If the recording has no usable heading, the ordinary field checks apply.

### Detect a recycled row key

A sortable table can keep the same slot numbers while the cities change places. If you use `data-id` as the key for `tbody tr`, check that it moves with the city. Recording this table associates key `1` with Boston and key `2` with Miami.

```html
<table>
  <thead>
    <tr>
      <th>City</th>
      <th>Tax</th>
    </tr>
  </thead>
  <tbody>
    <tr data-id="1">
      <th scope="row">Boston</th>
      <td>5</td>
    </tr>
    <tr data-id="2">
      <th scope="row">Miami</th>
      <td>4</td>
    </tr>
  </tbody>
</table>
```

Look for `expected[0].row_header` with the value `boston` in the snapshot. Moving the entire Boston row below Miami can pass. If Miami takes slot `1`, Spider reports `drift` for that row's non-key fields and exports them as `null`. A witness on the same cell and `--recover-at 75` cannot override this check. Choose a key that follows the city.

For a keyed table, only a heading previously associated with one other key triggers this check. If two current rows both say Boston, the check flags the one using Miami's key. New names, missing headings and names shared by several saved keys cannot establish a reassignment. A single row selected without a key, such as `tbody tr:first-child`, must keep its saved heading when one was recorded.

Use one direct `th scope="row"` with no spans or other header cells in the row. In a [supported ARIA grid or table](#detect-a-recycled-aria-grid-cell), use a leading `role="rowheader"`. Spider reads short visible inline text using the [label limits](#how-spider-checks-identity). It skips headers with `aria-label` or `aria-labelledby`. A heading can block a match but never select a replacement row.

### Catch a price from a different product

A store can reorder products while keeping the same slot numbers. If you use `data-slot` as the key for `article`, the selector `.price` and the witness `[itemprop=price]` can agree on the wrong product.

```html
<article data-slot="1" data-sku="P-1">
  <b class="price" itemprop="price">29</b>
</article>
```

Look for `fingerprint.product_sku` with the value `P-1` on the price field. A new price for P-1 can pass. If P-2 takes slot 1, Spider keeps the key, reports `drift` for the price, and exports `null`. A matching witness and `--recover-at 75` cannot override this check. To follow products when they move, use the SKU as the key if it uniquely identifies each row.

For each non-key field, Spider checks the nearest `data-sku` and `data-product-id` independently. It starts at the selected element and searches up to eight ancestors, stopping at the row. Each identifier must be nonblank and at most 256 bytes. Spider compares the exact values, including case and leading zeros, and skips the attribute being extracted. An empty or oversized attribute hides an outer value. Look for the saved `data-product-id` in `fingerprint.product_id`.

A saved identifier can block a match if it changes or disappears. It never adds confidence. Every identifier saved for the same field and key in approved memory must agree with the proposed element, even after a selector disappears. If you use one baseline across pages with different products, expect different identifiers to trigger review.

Run `python3 benchmarks/product_slots.py ./spider` from the repository root to [check all six product orders](../benchmarks/product_slots.py) with and without a renamed price class. Add `--recorder ./older-spider` to create the snapshots and memory with an older executable.

### Check a price when the SKU stays the same

A price can stay at 29 while its currency changes from USD to GBP. If you select `.price` and use `[itemprop=price]` as the witness, both selectors still find the same number.

```html
<article data-sku="A" data-variant-id="001">
  <div data-unit="L">
    <b class="price" itemprop="price" data-currency="USD">29.00</b>
  </div>
</article>
```

Use `article` as the row and `data-sku` as its key. Check the price field's `fingerprint` in the recording.

| Saved field      | Example | Comparison                                                                                                                                  |
| ---------------- | ------- | ------------------------------------------------------------------------------------------------------------------------------------------- |
| `price_currency` | `USD`   | Spider trims the code and uppercases three ASCII letters.                                                                                   |
| `price_unit`     | `L`     | Spider trims the unit and preserves case. Labels can contain up to six words and 64 bytes. A number such as `3` alone supplies no evidence. |
| `price_variant`  | `001`   | The variant ID must match exactly, including leading zeros.                                                                                 |

A change to 31.25 can pass. If a saved currency, unit, or variant changes or disappears, Spider reports `drift` for the price and exports `null`, even with `--recover-at 75`. The SKU stays available for review. When you use approved memory, the price must satisfy the saved checks from every layout. Spider rebuilds missing checks from the HTML inside older recordings.

Spider applies these checks to non-key fields that read `data-price`. On an element with the `price` token in `itemprop`, it also checks text and the `content` and `value` attributes.

Spider checks the closest `data-currency`, `data-unit`, and `data-variant-id` independently, starting at the element and searching up to eight ancestors within the row. Empty or oversized attributes hide outer values. Each raw attribute can contain up to 256 bytes. A class name such as `price` or a currency symbol alone supplies no evidence.

If the search finds no `data-currency`, Spider can also read `price_currency` from a Schema.org Offer. For example, changing only `content="USD"` to `content="GBP"` here triggers `drift` for the price.

```html
<article data-sku="A" itemscope itemtype="https://schema.org/Offer">
  <div><b class="price" itemprop="price">29.00</b></div>
  <meta itemprop="priceCurrency" content="USD">
</article>
```

Keep the whole Offer inside the selected row. Use one element with `itemprop="price"` and one `meta` with `itemprop="priceCurrency"`. You can wrap either one or both in a `div`. Spider follows up to 64 parent links from each property to the same Offer. If your row starts at the inner `div`, move it out to the `article` so it includes the owner.

Spider checks this pair when you read the price's text, `content` or `value`. A nested item owns its own properties. Spider skips the fallback for an Offer with `itemref`, duplicate properties or inactive markup along either path. An empty or invalid `data-currency` also blocks the fallback.

Record a page with a verified currency. If the recorded currency later changes or disappears, check the `drift` result before writing the amount. When the original page had no usable currency, this comparison cannot establish the unit of a bare number.

Run `python3 -I -B scripts/price_context.py ./spider` to [check price changes and recovery](../scripts/price_context.py) on synthetic pages. Add `--writer ./older-spider` to create the recordings with an older executable.

### Check a form field against its label

An input ID can stay the same when the price changes from an adult fare to a child fare. If you read `#fare` with `"attr": "value"`, record the page with a visible label.

```html
<div><input id="fare" value="42"></div>
<label for="fare">Adult fare</label>
```

The snapshot records `adult fare` in `fingerprint.reference`. A later value of `54` still passes. If the label changes to `Child fare`, Spider withholds the value, even with `--recover-at 75`. Inspect `checks` and confirm the new meaning before updating the snapshot.

For an explicit `label for`, Spider looks for a single matching control ID. The label can follow the input or sit outside the row. It must contain short, visible text. Missing or duplicate labels and duplicate IDs cannot confirm the saved association. An existing `aria-labelledby` or `aria-label` takes precedence. Spider skips this evidence for hidden inputs and when the field reads `id` itself.

The label can also wrap a single control. In this example, the text follows the input. Spider checks the text even when the ID and the selector still match.

```html
<label><input id="fare" value="42">Adult <em>fare</em></label>
```

The reader skips the contents of the control. A different selected option or textarea value can still pass. Keep the label short and visible. If you wrap more than one input or give one input two competing labels, Spider cannot confirm the saved name.

When a control has no individual label, Spider looks up to eight ancestors for the nearest `fieldset`. One visible `legend` can supply the group name. For example, changing `Adult fare` to `Child fare` in this markup triggers review.

```html
<fieldset>
  <legend>Adult fare</legend>
  <div><input id="fare" value="42"></div>
</fieldset>
```

A group name can identify a change of group. It cannot distinguish two fields within that group. Give each field its own stable selector.

### Distinguish controls with the same label

A postal code can belong to either the shipping or the billing address. Spider checks both the control's individual label and the nearest fieldset legend when both are available.

```html
<fieldset>
  <legend>Shipping address</legend>
  <input id="postal" name="zip" value="02110">
  <label for="postal">Postal code</label>
</fieldset>
```

Changing the value to `90210` can pass. Changing the legend to `Billing address` triggers review, even when an independent witness returns the same value. A saved legend can veto a match. It never raises the confidence score or approves a replacement by itself.

For a separately named control, `fingerprint.legend` stores a single visible legend of up to six words and 89 bytes, with ASCII case and whitespace normalized. Changing, losing, hiding or duplicating that legend prevents confirmation. Spider stops at the nearest fieldset within eight ancestors, even if it has no usable legend. If the original group name was empty, adding a legend alone does not trigger drift. [Compare the synthetic cases](../benchmarks/form_groups/).

### Check a named ARIA group

A form can group controls with ARIA instead of a fieldset. In this example, changing the heading to `Billing address` triggers review even when the section ID, individual label and postal code stay the same.

```html
<section id="address" role="group" aria-labelledby="title">
  <h2 id="title">Shipping address</h2>
  <input id="postal" name="zip" value="02110">
  <label for="postal">Postal code</label>
</section>
```

Spider checks the nearest non-fieldset ancestor with the single role `group` or `radiogroup` within eight levels. An unnamed inner group stops the search. A visible group can supply `aria-label` or up to four ordered `aria-labelledby` references. A present reference list takes precedence. A missing, repeated, hidden or ambiguous ID prevents confirmation even when `aria-label` still matches.

The optional `fingerprint.aria_group` stores the role and normalized name, such as `group: shipping address`. The name limit is six words and 89 bytes. Spider checks this evidence separately from the control label and fieldset legend. Losing or changing the saved group blocks a match. The group check never adds confidence or authorizes a replacement. Existing container markers must still agree.

### Check which form owns a control

Two address forms can label a field "Postal code". If you record the input below, changing `form="ship"` to `form="bill"` triggers review. The selector `#postal` still matches, but the value now belongs to the billing address.

```html
<form id="ship" aria-label="Shipping address"></form>
<form id="bill" aria-label="Billing address"></form>
<label for="postal">Postal code</label>
<input id="postal" form="ship" value="02110">
```

Spider stores the form name in `fingerprint.form_name`. On an `input`, `button`, `select`, `textarea` or `output`, an explicit `form` attribute must point to a single native `form` by ID. Spider checks the whole document. A missing or duplicate ID prevents confirmation even when the control sits inside a form with the expected name. A `div` with `role="form"` cannot own a control by ID. Spider skips the form name when the field reads the `form` attribute itself.

Without an explicit owner, Spider checks the nearest `form` or `role="form"` ancestor. It independently checks the nearest `role="region"` or named `section` without a role and stores that name in `fingerprint.region_name`. Each search stops after eight ancestors. An unnamed section without a role can wrap a field without changing its region.

Both checks use the [ARIA group naming rules](#check-a-named-aria-group). A change to either saved name can block a match even when the fieldset legend and witness agree. Names alone cannot distinguish two forms with the same name. Keep a stable row key and review any `drift` status before approving the new layout.

### Upgrade a saved baseline

The CLI rebuilds column and label associations from the original HTML in a saved snapshot. Version 1 and 2 snapshots and previously approved memory files can omit the grouped column, row header, fieldset legend, ARIA group, ARIA column, form name, region name, or product identifiers. Spider derives missing evidence from the embedded HTML without rewriting the file. Supplied names must agree with that HTML. Memory still requires every other saved field and value to match. Older readers may reject a newly saved file containing the optional fields. Keep a copy of the original if you need to roll back. If your Blood code passes older in-memory fingerprints directly to `recover`, run `extract` on the trusted original HTML first. Keep the old page until you’ve verified the results.

Use `--recover-at 75` to handle regenerated label IDs when the original selector still matches. The number of IDs and the combined name must stay the same, each replaced ID must disappear from the page, and the other identity checks must pass. [Compare strict and recovery modes on grouped prices](../benchmarks/associations/).

## How Spider checks identity

A baseline keeps structural information in each field's `fingerprint`. Spider checks it within the same row, using the row key to handle reordering. The previous field value never contributes to the score.

- A field can carry `id`, `itemprop`, `aria-label`, `data-testid`, `data-test-id`, `data-test`, `data-qa`, `data-cy`, `data-field`, `data-role`, `aria-labelledby` or `name`. Spider ignores attributes over 256 bytes and excludes the attribute being read.
- Spider looks up to four levels above the element, stopping before the row. It saves the nearest container's ID, data marker, accessible reference or name. If no ancestor in range has one, it uses the nearest accessible label or `itemprop`. When only the container identifies a field, the tag must also match.
- Spider checks short labels before the element and around wrappers. It recognizes plain text, short runs of text with inline formatting, definition terms and table headers. Labels can have up to six words and 96 bytes. Spider collapses whitespace, folds ASCII case and ignores purely numeric ASCII labels. A change from "Ships on" to "Last shipment" can stop a direct match even if the witness agrees.
- Spider combines the labels from up to four `aria-labelledby` IDs in the order listed. For example, if `billing period` resolves to **Monthly Rent**, changing the second label to **Tax** can block a match even when both IDs, the selector and the witness stay the same. Spider saves the combined text in `fingerprint.reference`. Each source can contain up to 16 inline nodes. If any ID is missing, hidden, repeated, ambiguous or self-referential, Spider ignores the entire reference.
- Spider distinguishes inactive markup and secondary regions from the main field. It checks the element and its ancestors for `hidden`, `inert`, `aria-hidden="true"`, hidden inputs, deleted or struck text, `template`, `noscript`, `script`, `style` and common inline declarations such as `display: none`. It also tracks `aside`, `nav` and nested `article` regions within a row. A schema can intentionally select inactive content. Ordinary CSS queries still return all matches.

For an inline `style` of up to 2,048 bytes, Spider looks for explicit hiding declarations and the keyword `line-through` in `text-decoration` or `text-decoration-line`. Comments, strings and function arguments can contain the same words without marking the price as stale. Spider reads the saved declarations. It does not compute the cascade, expand custom properties or load external stylesheets. A later rule that makes a hidden field visible can still require review. See [the crossed-out price example](memory.md#check-the-text-inside-a-matched-element).

Structural suggestions need at least 48 points and a lead of 10 over the runner-up. Automatic structural recovery requires all saved identity markers to agree, with a unique match in both pages. Both the proposal and its structural score must meet your threshold. Classes alone cannot authorize recovery. See [field statuses](pages/api.md#field-status) for the possible results.

## What changes at a threshold of 75

If ordinary matching fails, `--recover-at 75` enables additional checks. Each accepted replacement below scores exactly 75. Use 76 or higher to disable these checks and keep ordinary structural recovery. Read `checks[].detail` to see which evidence Spider used.

| Change                                          | Evidence required                                                                                                                                                                                                                                                 |
| ----------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| The selector moved to another active field      | Its label and identity both changed. One replacement retains the saved marker and exact label.                                                                                                                                                                    |
| The selector moved to a wrapper                 | The unmarked wrapper directly contains the marked field and has no conflicting projected attribute. With a matching marker, a label may gain a trailing "at" or "on".                                                                                             |
| A label gains or loses a colon                  | The field retains a unique marker and the label remains unique.                                                                                                                                                                                                   |
| Another field copies a marker                   | The original selector still finds a single active field with the saved label, tag, classes and marker. Other copies have distinct labels.                                                                                                                         |
| A generated label ID changes                    | The selector, tag, classes, other markers and unique referenced text survive.                                                                                                                                                                                     |
| A column moves                                  | The saved heading and tag identify one element. The original selector has at most one hit. Other saved markers must agree.                                                                                                                                        |
| The marker disappeared                          | A unique label and tag survive in the same container. At most one marker disappeared, with no contradictory or competing marker.                                                                                                                                  |
| An inactive or secondary copy kept the selector | Spider looks for a unique match in the saved region. Without a label, this requires a marker on the field and no configured witness.                                                                                                                              |
| Two layout copies match                         | Both retain the tag and classes and return identical trimmed attributes or single-node text. Their parent elements are adjacent siblings with the same tag and distinct classes. One copy retains the unique label and the other has neither a label nor markers. |

These checks require unique evidence in the baseline. A configured witness must select the replacement itself. Spider can ignore additional witness hits in explicitly inactive markup when the field has both a label and a marker. A missing witness, another active witness, an invalid value or a changed key blocks automatic recovery. Spider never recovers a key.

Spider checks up to 64 levels of context. Translations and reused labels can still lead to errors. Review representative pages before enabling recovery.

## Use existing snapshots

You can use version 1 and 2 snapshots with `test`, `diff`, `replay`, and `extract --baseline`. Spider [rebuilds missing fingerprint information](#upgrade-a-saved-baseline) from the embedded HTML in memory. It preserves the expected values and leaves the file unchanged.

The `learn` command requires **version 2 snapshots**. Its output is a **version 1 memory file** containing those snapshots. If you see `expected memory version 1 and snapshot version 2`, check the top-level `version` in each input. For a version 1 snapshot, record the original HTML and schema again under a new filename. Keep the original for comparison and for older readers that may reject newer fingerprint fields.

For example, the [bundled snapshot](../examples/regression.json) uses version 1. From the repository root, create a version 2 copy and compare the results.

```sh
dir=$(mktemp -d)
./spider record examples/original.html --schema examples/product.json --output "$dir/product.json"
./spider diff examples/regression.json "$dir/product.json"
```

Expect `{"ok":true,"changes":[]}`. Review any differences before approving a new recording. To [build a memory file](memory.md#try-a-page-with-two-layouts), use two to eight compatible version 2 snapshots with distinct HTML.

## Reproduce the offline comparison

Run the [mutation suite](../scripts/mutations.py) from the repository root with Python 3.10 or newer. The optional second binary lets you compare results and check that the current executable can use its snapshots.

```sh
python3 scripts/mutations.py ./spider
python3 scripts/mutations.py ./spider --before ./spider-0.4.0 --verbose
```

Each binary records and replays the original page, then extracts a changed page at `--recover-at 75`. The suite checks the exported price and exit status. A correct match exports the known price. An abstention leaves it `null`. A false positive exports a wrong price or supplies one when the page has no unique valid answer.

| Reader | Snapshot | Correct | Abstained | Valid prices withheld | False positives |
| ------ | -------- | ------: | --------: | --------------------: | --------------: |
| 0.2.0  | v1       |       5 |        11 |                     7 |               8 |
| 0.3.0  | v1       |      10 |        14 |                     3 |               0 |
| 0.3.0  | v2       |      10 |        14 |                     3 |               0 |
| 0.4.0  | v2       |      10 |        14 |                     3 |               0 |
| 0.5.0  | v2       |      10 |        14 |                     3 |               0 |

These 24 synthetic cases exercise specific failure modes. Thirteen have a known valid price. The current matcher withholds three of those prices for review because only styling survived, the old selector points to a different price, or the witness disappeared. The first of these was a correct match in 0.2.0. The counts describe this suite only.

The [column comparison](../benchmarks/columns.py) tests every ordering of four numeric columns across three keyed rows. It also reverses the rows and changes every value. Run it with an older recording to check snapshot compatibility.

```sh
python3 benchmarks/columns.py ./spider --recorder ./spider-0.4.0 --check
```

Spider 0.4 returned 216 wrong values out of 288. With the same snapshots, 0.5 withheld those 216 by default and recovered all 216 at 75. The other 72 stayed correct. These results cover flat tables with distinct headings. See the [extraction benchmarks](../benchmarks/README.md#extraction-accuracy) for other cases.
