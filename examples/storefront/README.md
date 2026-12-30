# Read a Shopify-style catalog

Use `spider catalog URL` with a storefront you have permission to read. The URL must include its HTTP or HTTPS scheme. Spider uses the URL's origin and ignores any supplied path, query or fragment.

```sh
./spider catalog "$STORE_URL" > variants.json
```

To exercise the command on a local fixture without contacting a store, run `python3 scripts/storefront.py ./spider` from the repository root. The fixture checks pagination, duplicate variants, empty results, rejected redirects, robots exclusions and malformed responses.

The equivalent Blood call returns a JSON array as a string, including its final newline.

```blood
let data = spider.catalog(url)?
```

## How the catalog is read

Spider retrieves the site's robots policy, then requests `/collections.json?page=1&limit=250`. For each new collection with a positive `products_count`, Spider reads `/collections/<handle>/products.json?page=1&limit=250`. Both lists advance until an empty page, including when an earlier page had fewer than 250 entries. A collection's count can include products that are unavailable through the public endpoint.

Spider emits each numeric variant ID once, keeping the first collection in response order. It does not request product pages or images. The returned links and image references are store-provided data.

```json
[
  {
    "name": "Notebook - Large",
    "price": "14.90",
    "category": "Summer Sale",
    "brand": "Paper",
    "identifier": 102,
    "sku": "NB-L",
    "stock": 0,
    "image_url": "/never-fetch.jpg",
    "url": "https://store.example/collections/summer-sale/products/notebook",
    "description": "Blue & green",
    "old_price": "19.00",
    "barcode": "0005"
  }
]
```

- `name` combines the product and variant titles, omitting the default variant title.
- `price` and nonzero `compare_at_price` values retain their decimal strings. Missing or zero comparison prices produce an empty `old_price`.
- `category` comes from the collection handle. `brand` comes from the product vendor.
- `identifier` is an unsigned integer. Consumers using floating-point numbers for JSON integers should preserve precision when reading large IDs.
- `stock` is `null` for an available variant and `0` for unavailable or unspecified availability. Exact quantities are unknown.
- `sku`, `barcode` and the first image's `src` default to empty strings. The description is whitespace-normalized text from `body_html`.

## Behavior and limits

Requests use the crawler's standard user agent, robots checks, same-origin redirect policy, timeout and retry behavior. Requests run sequentially with a delay of at least 250 ms or the robots crawl delay, whichever is longer. This reader uses public endpoints without a login or cookies. It requires collection and product handles of 1 to 255 ASCII letters, digits, hyphens or underscores.

One run accepts up to 256 catalog page requests including redirect hops, 2 MiB per response, 32 MiB of response bodies, 10,000 distinct variants and 32 MiB of JSON output. A repeated consecutive page, malformed content, disallowed request or exceeded limit fails the run before any records are written. The command exits with code 0 for success, 1 for an empty catalog (`[]`) and 2 for errors.
