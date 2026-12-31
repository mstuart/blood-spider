# Discover records without a schema

Use `spider discover` to inspect an unfamiliar HTML page for products, listings, and table rows. Each result includes evidence you can check against the page before writing an [extraction schema](pages/api.md).

Run these commands from the repository root with a built Spider binary.

```sh
./spider discover examples/discover.html
./spider discover examples/discover-table.html --output fair.json
```

The [shop example](../examples/discover.html) has two product cards with different classes. The first card includes a crossed-out price. The second lacks an explicit currency code.

| Name        | SKU   | Price    | Currency | URL      |
| ----------- | ----- | -------- | -------- | -------- |
| Field Notes | FN-18 | `29.00`  | `USD`    | `/notes` |
| Pocket Map  | PM-12 | `$12.50` | Empty    | `/map`   |

Spider takes `29.00` from the `content` attribute on the element marked `itemprop="price"`. It keeps the dollar sign on the second card because the only evidence is the displayed amount. Several currencies share that symbol. Spider leaves `currency` empty unless the page supplies a three-letter code.

The [book fair example](../examples/discover-table.html) writes three records to `fair.json`. The first describes an event from JSON-LD. The other two come from rows in the table.

## Review the evidence

The result contains `items`, `pagination`, and `issues`. Inspect each item's `source`, `location`, and `evidence` alongside its values. This entry from the first card identifies the price element.

```json
{
  "field": "price",
  "via": "itemprop: price",
  "location": "/*[1]/*[2]/*[2]/*[2]/*[5]"
}
```

Each `/*[n]` selects the nth element child in the parsed tree, counting from 1. Hidden elements still take up positions. You can use the location as an XPath on the same saved page. This command reads the price element's `content` attribute and returns `"29.00"` in `data.value`.

```sh
./spider extract examples/discover.html --xpath '/*[1]/*[2]/*[2]/*[2]/*[5]/@content'
```

JSON-LD locations start with the one-based script number followed by a [JSON Pointer](https://www.rfc-editor.org/rfc/rfc6901). For example, `script[1]/@graph/1/offers/price` refers to the second graph member's offer in [the JSON-LD example](../examples/jsonld.html).

Each item has a `kind`, a required `name`, and string fields for `url`, `image`, `price`, `currency`, `sku`, and `description`. Empty strings indicate missing, rejected, or unresolved values. Table items also have `columns` with each recognized header's lowercase `label`, cell `text`, and `location`. Other items have an empty `columns` array.

| Source      | How Spider finds the record                                                                                                                                                                                        |
| ----------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `jsonld`    | Named objects in inline JSON-LD, including nested objects and members of an explicit `ItemList`. A single offer can supply a price and currency. Spider leaves price fields empty for arrays with multiple offers. |
| `microdata` | Elements with a supported `itemtype`. A nested brand's name stays separate from the product's name.                                                                                                                |
| `table`     | Flat tables with one header row and at least two labeled columns. If no stronger name exists, an unrecognized first column can supply the row name. Merged cells prevent header mapping.                           |
| `repeated`  | At least two sibling elements of the same tag with a name and supporting evidence, such as a link, price, or description. Matching CSS classes are optional.                                                       |
| `article`   | A single product card in an `article` element with a name and price.                                                                                                                                               |
| `document`  | A page-level name and price when no more specific record was found. The location is `/`.                                                                                                                           |
| `opengraph` | Product or article metadata with `og:type` and `og:title` in the head.                                                                                                                                             |

Spider recognizes the [supported article types](articles.md#check-the-metadata), `Product`, `Event`, `JobPosting`, `Recipe`, `Book`, `Course`, `Movie`, `SoftwareApplication`, `Restaurant`, and `LocalBusiness` in JSON-LD and microdata. Use [the JSON-LD reader](jsonld.md) for the full objects or other types.

Spider keeps separate records when multiple sources describe the same item. Compare them before importing. Within an HTML record, explicit properties, data attributes, and column headings take precedence over visual cues such as heading tags and class names. If two equally strong signals disagree, Spider leaves the field empty and marks its evidence `ambiguous`. A record without a resolved name is omitted. Discovery can miss records or group unrelated fields. For recurring checks, use a schema with [independent witnesses](adaptive.md).

## Check a price before you import it

A JSON-LD offer can list both a current price and a crossed-out price. Spider prefers the direct `price`. When the property is absent, Spider can use one plain `priceSpecification` from that offer.

```json
{
  "@type": "Offer",
  "priceCurrency": "USD",
  "priceSpecification": [
    { "@type": "UnitPriceSpecification", "price": "5.25" },
    { "price": "7.00", "priceType": "https://schema.org/StrikethroughPrice" }
  ]
}
```

For this offer Spider uses `5.25` and records the source ending in `/priceSpecification/0/price`. It ignores a specification with `priceType`, membership, region, quantity or unit requirements. Two eligible specifications leave the price blank. A specification can omit its type or declare `PriceSpecification` or `UnitPriceSpecification`. Check dates, stock and eligibility yourself before displaying an offer.

In microdata, the amount and currency must belong together. If a product has multiple nested offers, inspect the original records. Spider leaves the fields blank to avoid pairing an amount from one offer with the currency of another.

## Inspect pagination and crawl pages

You can pass an HTTP(S) URL with [network options](pages/api.md#network-and-crawl-options). A single `discover` request never follows discovered links or loads external JSON-LD. Spider reads the supplied HTML unless you explicitly select a renderer.

The shop example reports `?page=2` once in `pagination`. Each hint has `rel` (`next` or `prev`), `url`, `source`, and `location`. Spider checks link relations, then accessible labels and common English link text. Identical direction and URL pairs collapse to the first occurrence. URLs retain their original relative or absolute form. Check their destination before making a request.

Use `crawl --discover` when you want Spider to visit multiple pages. Replace the URL with a site you can crawl.

```sh
./spider crawl https://example.org/shop --discover --paginate --depth 2 --limit 3 --stream
```

With `--paginate`, Spider follows at most one next page per response. It checks `rel="next"` first, then an accessible name such as `aria-label="Next page"`, then link text such as `Next`. Multiple controls can point to the same URL. If the strongest controls point to different URLs, Spider stops that branch. It also stops on a cycle or a robots exclusion. Same-origin, depth and page limits still apply. Keep `--paginate` on resume.

The `pagination` array is evidence for review. The crawler reads links directly from HTML and skips disabled and nofollow controls. To select a site-specific link instead, replace `--paginate` with `--follow 'a.more'`.

Each output record includes the page URL in `source` and the complete report in `discovery`, including pages with no items. Omit `--stream` for a JSON array or use `--format jsonl` for buffered JSON Lines.

## Handle partial results

- Exit `0` means Spider found at least one item and recorded no JSON-LD issues. Check ambiguous fields separately.
- Exit `1` means no items were found or at least one script was rejected. Spider retains other results. Review the script number and [issue reason](jsonld.md#handle-incomplete-reports) in `issues`.
- Exit `2` indicates invalid options, an operational failure, or a limit. A previous output file or earlier streamed records may remain.

Limits include 2 MiB of HTML, 100,000 HTML nodes, 128 levels of DOM traversal, 10,000 items, 128 labeled cells per row, 256 pagination hints, and a 4 MiB budget for item values, labels, and evidence. The [JSON-LD limits](jsonld.md#handle-incomplete-reports) also apply. Spider skips oversized fields, including names over 512 bytes, prices over 64 bytes, SKUs over 256 bytes, and text runs over 4,096 bytes.

## Use the Blood API

`spider.discover(html)` needs no capabilities. It returns a `Discovery` with `Vec<DiscoveredItem>`, `Vec<DiscoveredLink>`, and `Vec<JsonLdIssue>` fields. Handle `ExtractError.Html` for parsing errors and `ExtractError.Limit` for resource limits.

```blood
namespace examples

test "read a saved product card" {
    let html = r#"<article><h2>Map</h2><span itemprop="price">12.50</span></article>"#
    let report = spider.discover(html)?
    assert report.issues.is_empty() && report.items.len() == 1
    assert report.items[0].name == "Map" && report.items[0].price == "12.50"
}
```
