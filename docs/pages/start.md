# Catch a wrong price

A notebook costs **29.00**. After a redesign, your scraper reports **49.00** and exits successfully. In this guide, you'll reproduce the mistake, inspect the conflicting prices, and turn a reviewed page into a regression test.

Already have the CLI and examples? [Run the two commands](#catch-the-mismatch) to see the failure. All three sample pages work offline.

## Download the CLI

[Download the latest native archive](https://github.com/mstuart/blood-spider/releases/latest) for Linux x86-64 or ARM64, Apple silicon, or Windows x86-64. Verify it against `SHA256SUMS.txt` on the release page. Extract the archive and open a terminal in the folder containing `spider` and `examples/`.

Run `./spider --version`. Use the examples packaged with that version. In PowerShell, replace `./spider` with `.\spider.exe`. If the executable is on your `PATH`, use `spider`.

## Catch the mismatch

Run both commands on the same HTML file. The second command intentionally exits with code `1`.

```sh
./spider extract examples/changed.html --css .price --values
./spider extract examples/changed.html --baseline examples/regression.json
```

The first command prints `["49.00"]`. The second finds a conflict for product `FN-01` and leaves `data.price` as `null`. Look in `checks` for the two prices. The [baseline](../../examples/regression.json) includes the original page and a second way to find the price.

[Record your own baseline](#record-a-baseline) or [try a simpler selector](#try-one-selector). If you're working from source, build the CLI first.

## Build the CLI

To build from source on Linux x86-64, install [Blood 0.0.27](https://github.com/anomalyco/blood/releases/tag/v0.0.27), Clang 16 or later, and Git. The first dependency fetch needs access to GitHub. For other installation options, see [Homebrew](../homebrew.md) or [Docker](../docker.md).

1. Clone the default branch. To use another branch, choose **Code → Download ZIP** on that branch, extract the archive, and skip to step 2 in the folder containing `package.blood`.

```sh
git clone --depth 1 https://github.com/mstuart/blood-spider.git
cd blood-spider
```

2. Fetch the dependencies and build the CLI.

```sh
blood pkg fetch
blood build --release --frozen -o spider
./spider --version
```

Check that the version matches the `version` in `package.blood`. Run the remaining commands from this directory.

## Try one selector

Read the heading in [original.html](../../examples/original.html). The `--values` flag returns a JSON array of matching strings.

```sh
./spider extract examples/original.html --css h1 --values
```

Expect `["Field Notes"]`. To read the product identifier, replace `--css h1` with `--xpath '//article/@data-sku'`. You should get `["FN-01"]`. For a Markdown table, replace `--values` with `--format markdown`.

## Record a baseline

The [product schema](../../examples/product.json) selects one row per `article` and uses the SKU to identify the product. A second CSS selector called a **witness** checks the price independently. On the original page, both selectors match the same `span`. Choose two different clues for the same field, such as a CSS class and a product attribute. If both selectors follow the same mistake, they can agree on the wrong value.

```json
{
  "name": "price",
  "css": ".price",
  "witness": "[itemprop=price]",
  "type": "number"
}
```

Run the full schema and check the row before recording it.

```sh
./spider extract examples/original.html --schema examples/product.json
```

Look for `"ok":true` and this `data` object in the result.

```json
{ "sku": "FN-01", "title": "Field Notes", "price": 29.0 }
```

Save the reviewed page as a baseline. The snapshot includes the HTML, schema, expected values, and structural fingerprints. Keep snapshots containing private data out of version control. The `--output` flag replaces an existing file at the same path.

```sh
./spider record examples/original.html --schema examples/product.json --output baseline.json
./spider test baseline.json
```

The first command writes `baseline.json` silently. The test runs the saved schema on the saved page and prints `{"ok":true,"changes":[]}`.

## Try the redesign

In [changed.html](../../examples/changed.html), the store moves the current price to a new element.

```html
<s class="price">49.00</s>
<strong itemprop="price">29.00</strong>
```

Try the original selector alone.

```sh
./spider extract examples/changed.html --css .price --values
```

The command succeeds and prints `["49.00"]`. Now check the same page against your baseline.

```sh
./spider extract examples/changed.html --baseline baseline.json
```

Expect exit code `1`. In `checks`, the `price` entry reports `conflict`. Its `value` is `"49.00"` and its `witness_value` is `"29.00"`. Spider sets `ok` to `false` and `data.price` to `null` so your importer can reject the row.

To see which elements supplied the two prices, save an [offline report](../inspect.md).

```sh
./spider inspect examples/changed.html --baseline baseline.json --output review.html
```

This also exits with `1` and writes `review.html`. Open it in a browser, select **price**, and switch between **Primary** and **Witness**.

In [moved.html](../../examples/moved.html), the store removes the `.price` class entirely.

```sh
./spider extract examples/moved.html --baseline baseline.json
```

This time the witness alone finds `29.00`. The price check reports `candidate`, the exported price stays `null`, and Spider exits with `1`. Review the suggested selector in `detail` before you [update the baseline](guide.md#update-a-baseline). Spider leaves your schema unchanged.

## Add the test to CI

Choose the check that matches your job.

| What should fail the job?                              | Command                            |
| ------------------------------------------------------ | ---------------------------------- |
| The same saved page now produces different data        | `test SNAPSHOT`                    |
| A fresh capture differs from the reviewed values       | `test SNAPSHOT --against PAGE`     |
| A field needs review, even when a new price is allowed | `extract PAGE --baseline SNAPSHOT` |

Use the snapshot shipped with the CLI to test the reader on every build. This runs offline and should exit with `0`.

```sh
./spider test examples/regression.json
```

To check a fresh capture against your own snapshot, pass the saved HTML file to `--against`. The redesigned page demonstrates a failing test.

```sh
./spider test baseline.json --against examples/changed.html
```

The test exits with `1` and identifies the affected product and field.

```json
{
  "ok": false,
  "changes": [
    {
      "key": "FN-01",
      "field": "price",
      "reason": "conflict",
      "before": "29.00",
      "after": "49.00"
    }
  ]
}
```

Here, `after` is the text the primary selector found. Use `extract --baseline` to see both observations before deciding which price to accept.

## Troubleshoot the example

| Symptom                                                          | What to check                                                                                                                                                                                                                                                                |
| ---------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `expected a regular file` with exit code `2`                     | Check the input paths with `ls -l`. A missing file can trigger this error. Run from the directory containing `examples/` and [record the baseline](#record-a-baseline) before using it. The limits here are 2 MiB for HTML, 128 KiB for a schema, and 16 MiB for a snapshot. |
| `[]` with exit code `1`                                          | The selector matched nothing. Try `--css h1 --values` on the original page. If it returns `["Field Notes"]`, check the selector against the HTML in the file you're reading.                                                                                                 |
| `cannot record unverified fields or multiple rows without a key` | Run `extract --schema` on the same file and inspect `checks`. Use `original.html` for this example. For your own pages, [give each row a unique key](guide.md#define-a-row-and-its-identity) and resolve failed checks before recording again.                               |

See the [exit code reference](api.md#exit-codes-and-output) for other failures.

## Read a page with a table and links

The [harbor guide](../../examples/harbor-guide.html) mixes boarding instructions, a table, and links to other trips. Compare `--main` and the experimental `--focus` reader on this saved page.

```sh
./spider markdown examples/harbor-guide.html --main
./spider markdown examples/harbor-guide.html --focus
```

Both commands keep the boarding instructions. Only `--main` keeps the links under `More trips`. For a [story body](../query.md#read-the-body-of-a-story), use `prose`. [Compare the readers](api.md#choose-a-markdown-reader) before processing a batch.

If you need a specific boarding point, select it directly from the saved page.

```sh
./spider extract examples/harbor-guide.html --css 'tr:has(td:contains("Botanical garden")) td:last-child' --values
```

Expect `["North Pier"]`. The selector finds the row containing `Botanical garden` and reads its last cell.

## Try your own page

For an unfamiliar layout, start by [discovering products and table rows](../discover.md), [reading an article](../articles.md), or [extracting a JSON-LD offer](../jsonld.md).

To [crawl a site](guide.md#crawl-one-origin), install curl 8.4 or later for HTTPS, cookie jars, and request plans. On Linux and macOS you can also [reuse HTTPS connections](../https.md).
