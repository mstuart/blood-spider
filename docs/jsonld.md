# Extract embedded JSON-LD

Use `spider jsonld` to read product offers, article headlines, and other structured data from HTML. Run these commands from the repository root with the [sample product page](../examples/jsonld.html).

```sh
./spider jsonld examples/jsonld.html --type Offer
./spider jsonld examples/jsonld.html --type Product --output product.json
```

The first command finds the offer inside the second object in the page's `@graph`.

```json
{
  "scripts": 1,
  "items": [
    {
      "script": 1,
      "pointer": "/@graph/1/offers",
      "value": { "@type": "Offer", "price": "29.00", "priceCurrency": "USD" }
    }
  ],
  "issues": []
}
```

The second command saves a report with the whole product in `product.json`, including the SKU and nested offer. You can also pass an HTTP(S) URL with the usual [network options](pages/api.md#network-and-crawl-options). The extractor never requests script sources or remote contexts. It reads the HTML as supplied unless you explicitly run a renderer first with `--renderer`.

## Choose objects

Omit `--type` to return root objects in page order. Spider unwraps arrays and returns the members of `@graph` in place of the graph wrapper. Nested properties stay in their parent object.

With `--type NAME`, Spider also searches nested objects and arrays, skipping `@context` definitions. Each matching object appears once, even if several entries in its `@type` array match. Names are case-sensitive. `Product` matches `Product`, `http://schema.org/Product`, and `https://schema.org/Product`. Use the full URL for an exact URL match. Spider does not expand aliases, follow `@id` references, or validate claims against a vocabulary.

`scripts` counts script tags with the media type `application/ld+json`, including rejected scripts. Spider ignores case and media type parameters. Each item's `script` number starts at 1 among those tags. Its `pointer` is a [JSON Pointer](https://www.rfc-editor.org/rfc/rfc6901) within that script, with zero-based array indexes. An empty pointer refers to the root.

## Handle incomplete reports

Exit code `0` means Spider found at least one match and recorded no issues. Exit code `1` means no matches or at least one issue. Check `issues` before importing any values. Spider skips each rejected script in full and keeps results from the other scripts.

| Reason          | What to check in the numbered script                                      |
| --------------- | ------------------------------------------------------------------------- |
| `empty`         | The script body contains no data.                                         |
| `external`      | The tag specifies `src`. Spider only reads inline data.                   |
| `invalid_json`  | The body fails strict JSON parsing, including the 32-level nesting limit. |
| `duplicate_key` | An object repeats a key, including equivalent Unicode escapes.            |
| `invalid_node`  | A root or graph member is a scalar or null.                               |
| `invalid_type`  | An `@type` value must be a string or an array of strings.                 |

Exit code `2` indicates invalid arguments, an operational failure, or a page limit. A previous output file can remain in place. Spider accepts up to 2 MiB of HTML, 100,000 HTML nodes, 256 JSON-LD scripts, and 100,000 JSON values across scripts. It limits pointers to 4,096 bytes, results to 10,000 items, and the combined size of matched source values and their pointers to 4 MiB.

## Read several saved pages

Use `spider batch jsonld` to read HTML from standard input in one offline process. Send one JSON string per line. The optional `--type NAME` filter applies to every page. Spider treats filenames and URLs in the stream as literal text.

Run this example from the repository root. It sends the sample product page twice and inserts a broken script before the second copy. Expect exit code `1` because that page needs review.

```sh
python3 - <<'PY' | ./spider batch jsonld --type Offer
import json
from pathlib import Path

html = Path("examples/jsonld.html").read_text(encoding="utf-8")
print(json.dumps(html))
print(json.dumps('<script type="application/ld+json">bad</script>' + html))
PY
```

Each reply occupies one line in input order. The first contains `"ok":true` and a `jsonld` object matching the offer report above. The second contains `"ok":false`, the offer from script 2 in `jsonld.items`, and an `invalid_json` issue for script 1 in `jsonld.issues`. Script numbers restart on each page.

Check each reply before importing data.

- Spider sets `ok` to `true` only when the report contains at least one match and no issues. Every report includes `scripts`, `items`, and `issues`.
- An invalid input record or a page over the [JSON-LD limits](#handle-incomplete-reports) returns `ok: false` and an `error` string in place of `jsonld`. For example, `{"ok":false,"error":"limit"}` rejects that page. Spider continues with the next line.

The process exits with code `0` if every reply succeeds or the stream is empty, and `1` if any reply has `ok: false`. Invalid arguments, [framing errors](pages/api.md#process-saved-pages-in-a-batch), or I/O failures stop the stream with code `2`.

For other languages, [check each page's report in Python, Node.js or Rust](integrations.md#read-json-ld-from-several-saved-pages).

## Read a report in Blood

Call `spider.jsonld(html, type_name)` with an HTML string and a type name. Pass `""` to omit the filter. The function needs no capabilities. It returns a `JsonLdReport` with `scripts`, `items`, and `issues`. Each item's `value` is a `std.json.Value`.

```blood
namespace examples

test "read the SKU from a product" {
    let html = r#"<script type="application/ld+json">{"@graph":{"@type":"Product","sku":"FN-18"}}</script>"#
    let report = spider.jsonld(html, "Product")?
    assert report.issues.is_empty() && report.items.len() == 1
    let product = report.items[0].value
    assert product.get("sku")?.as_str() is .Some(_)
}
```

Handle `JsonLdError.Html` for HTML parsing failures, `JsonLdError.Limit` for page limits, and `JsonLdError.Filter` for a type name longer than 8,192 bytes or with surrounding whitespace.
