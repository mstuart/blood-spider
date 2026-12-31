# Catch a wrong price

A store redesign can leave a selector pointing at a crossed-out price. In this example, you'll record a known-good page, compare two revisions, and turn the original into a regression test. All three HTML files ship with the project.

For unfamiliar pages, [discover products and table rows](../discover.md) without a schema. To start with an article or a product offer, build the CLI below and try the [article](../articles.md) or [JSON-LD](../jsonld.md) example.

## Build the CLI

Use [Blood 0.0.27](https://github.com/anomalyco/blood/releases/tag/v0.0.27), Clang and Git. Linux x86-64 is the tested target. Install curl 8.4 or later for HTTPS, cookie jars and request plans. On Linux and macOS you can also [reuse HTTPS connections](../https.md). See the [Homebrew](../homebrew.md) and [Docker](../docker.md) guides for other installation options. If you downloaded the source ZIP, open the extracted directory and start at `blood pkg fetch`.

```sh
git clone https://github.com/mstuart/blood-spider.git
cd blood-spider
blood pkg fetch
blood build --release --frozen -o spider
./spider --version
```

Expect `spider 0.25.0`. The first fetch needs access to GitHub. The remaining steps use local fixtures.

## Try one selector

Read the title in [original.html](../../examples/original.html).

```sh
./spider extract examples/original.html --css h1 --format markdown
```

The row should contain `Field Notes`. For attributes, try `--xpath '//article/@data-sku'` in place of `--css h1`. The result is `FN-01`.

## Record a baseline

The [product schema](../../examples/product.json) chooses one row per article and uses the SKU as its identity. The price has two sources of evidence. The CSS class identifies the price the store styles, while the `itemprop` attribute identifies the price the store labels.

```json
{
  "name": "price",
  "css": ".price",
  "witness": "[itemprop=price]",
  "type": "number"
}
```

Run the full schema against the original. Inspect the values before treating them as a reference.

```sh
./spider extract examples/original.html --schema examples/product.json
./spider record examples/original.html --schema examples/product.json --output baseline.json
./spider test baseline.json
```

The test should print `{"ok":true,"changes":[]}`. The snapshot contains the page, the schema, expected values and structural fingerprints. Keep it private if the page contains personal data.

## Try the redesign

In [changed.html](../../examples/changed.html), the original class now selects an old price.

```html
<s class="price">49.00</s>
<strong itemprop="price">29.00</strong>
```

```sh
./spider extract examples/changed.html --baseline baseline.json
```

Expect exit code `1`. The price check reports `conflict`. It preserves both observations in `value` and `witness_value`. The row has `ok: false` and `data.price` is `null`. Your importer can reject that row without guessing which price is current.

In [moved.html](../../examples/moved.html), the class disappears. Run the same command with `examples/moved.html`. The result is a `candidate` for review. Spider never writes that suggestion back to your schema.

## Add the test to CI

```sh
./spider test examples/regression.json
./spider test examples/regression.json --against examples/changed.html
```

The first command passes. The second intentionally exits with `1`. Use the first in CI to catch a change in the extraction engine. Point `--against` at a fresh capture to detect a change in the page.

To examine the price conflict, run `./spider inspect examples/changed.html --baseline examples/regression.json --output review.html`. The command exits with `1` and saves a [report](../inspect.md) you can open offline.

Continue with the [guide](guide.md) for browser rendering and resumable crawls, or open the [reference](api.md) for the library API.
