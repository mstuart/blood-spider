# Inspect a saved page

A selector can match one element and still return the wrong price. Use the [interactive example](#create-a-report) to compare the old price with the current one. The report works offline after you save it.

## Create a report

From the project root, run this command with Spider 0.4 or later.

```sh
./spider inspect examples/changed.html \
  --baseline examples/regression.json --output review.html
```

This example exits with `1` and writes `review.html`. Open the file in a browser. Spider found a conflict that needs review. A successful report with no issues exits with `0`. Invalid input or an operational error exits with `2`.

1. Select the **price** field for row `FN-01`. The saved value is `29.00`.
2. Choose **Primary**. The selector `.price` finds `49.00` in a crossed-out element.
3. Choose **Witness**. The independent selector `[itemprop=price]` finds `29.00`. Spider leaves the exported price empty because the observations disagree.
4. Select an element in **Document tree** to generate a CSS selector. Choose **Copy selector** to reuse it or **Save matches** to save the previewed values as a JSON array.

The report includes the complete HTML, field values, and diagnostics. Treat it as sensitive. Spider opens a saved file only. It doesn't download assets or execute the inspected page's scripts. The inspector itself uses a built-in script. Keep the HTML file intact.

## Test a selector

For a page without a schema, run `./spider inspect examples/original.html --output inspect.html`. Enter `article` as the selector and `data-sku` as the attribute, then choose **Run query**. Expect `FN-01`. Clear the attribute to read the text, or select **XPath** and try `//article/@data-sku`.

To see native field checks alongside the preview, pass `--schema examples/product.json`. Use `--baseline` instead to compare with a snapshot. You can add `--recover-at 75` with a baseline to inspect [automatic recovery](adaptive.md). The inspector never writes to a snapshot.

**Within this row** scopes CSS to the selected row. For schema fields, the inspector converts a leading `/` to `./` when a row is selected so the preview starts in that row. For a relative XPath you enter yourself, start with `.//`. An absolute XPath starts at the document root. The checkbox is unavailable when the browser can't resolve a unique row. Confirm the scope before copying a selector.

## Verify a change

Spider computes the initial checks using the native extraction engine. Interactive previews use the browser's parser and selector engines. They can differ on malformed markup, text spacing, and XPath support. Editing a query leaves the original checks unchanged. Validate the result with the CLI before changing your schema.

```sh
./spider extract examples/changed.html --css '[itemprop=price]'
```

Expect `29.00`. If you promote that selector to the primary field, choose a different source of evidence for the witness. Keep an example where the old selector still matches the wrong element.

A saved page can contain up to 2 MiB of HTML. Checks are limited to 8 MiB, and a report to 32 MiB. The preview shows 100 entries at a time, up to 10,000 values and 4,194,304 UTF-16 code units. Narrow an oversized query or use [streaming extraction](pages/guide.md#stream-each-page).
