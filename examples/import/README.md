# Import crawl seeds

Read local UTF-8 files and print a JSON array of canonical HTTP(S) URLs. Import runs offline. The commands below all return the same two URLs.

```sh
./spider seeds examples/import/sitemap.xml --from sitemap
./spider seeds examples/import/rss.xml --from feed
./spider seeds examples/import/atom.xml --from feed
./spider seeds examples/import/pages.csv --from csv
```

```json
["https://example.org/catalog/a","https://example.org/catalog/b"]
```

Use shell redirection to save the array, for example `./spider seeds examples/import/pages.csv --from csv > seeds.json`. Review the origins before using the list for a crawl. Importing a file never starts a crawl.

| Format | How Spider chooses URLs |
| --- | --- |
| Sitemap | Read direct `url/loc` children of `urlset`. For a `sitemapindex`, return each `sitemap/loc` URL without opening the referenced sitemap. By default, ignore extension elements such as image locations and language alternates. |
| RSS | Read `channel/item/link` in RSS 2.0, falling back to a permalink GUID when an item has no link. For RSS 1.0, read item links under an RDF root. Ignore channel links. |
| Atom | Read direct `entry/link` elements with `rel="alternate"` or no `rel` and take their `href`. Other relations and entries without matching links contribute no URLs. |
| CSV | Require a header with exactly one `url` column, ignoring case and surrounding whitespace. Each data row must have the same number of columns. Use commas and LF or CRLF. Double quotes allow embedded commas and line breaks. Write a literal quote as two consecutive quotes inside a quoted field. A UTF-8 BOM is accepted. |

Leading and trailing whitespace is trimmed. Each URL must be absolute after resolution and pass the crawler's URL checks. Unresolved relative URLs, credentials, and unsupported schemes fail the entire import. Spider normalizes hosts, ports and path segments, drops fragments and keeps the first occurrence of each canonical URL. An empty valid source returns `[]` and the CLI exits with code 1.

## Import RSS 2.0 permalinks

An item with no `link` can supply a URL in its direct `guid` element. For example, `<guid>https://example.org/catalog/a</guid>` contributes the same URL as `<guid isPermaLink="true">https://example.org/catalog/a</guid>`.

Spider skips GUIDs marked `isPermaLink="false"`, even when they look like URLs. Without the attribute, Spider considers only values starting with `http://` or `https://`. Explicit permalinks must pass the URL checks. Multiple direct GUIDs on an item without a link fail the import. If an item has a `link`, Spider ignores the GUID regardless of element order.

## Resolve relative feed links

Pass the URL where you downloaded the RSS or Atom feed as `--base-url`. Spider uses it to resolve relative links in the saved file. It never requests the URL.

```sh
./spider seeds examples/import/relative.xml --from feed --base-url https://example.org/feeds/latest.xml
```

```json
["https://example.org/catalog/a","https://example.org/catalog/sale/b"]
```

The example feed sets `xml:base="../catalog/"` on the root. Spider resolves that path against the feed URL, then resolves the first entry's `href="a"` inside the catalog. The second entry adds `xml:base="sale/"`, which applies only to that entry.

Spider follows `xml:base` from the feed root through the enclosing RSS channel and item or Atom entry to each selected link. An absolute HTTP(S) base replaces earlier bases. If the file already supplies an absolute base for every relative link, omit `--base-url`. An absolute link needs no base.

Use a full HTTP(S) URL without credentials. A relative link with no usable base fails the import. Spider never guesses a base from a local path or a channel link. RSS permalink GUIDs, sitemap locations and CSV URLs still require absolute URLs. Review the output before crawling because a feed can link to other origins.

## Include language alternates

Add `--alternates` after `--from sitemap` to include translated pages. The example adds the German version of the first page and drops its duplicate English URL.

```sh
./spider seeds examples/import/sitemap.xml --from sitemap --alternates
```

```json
["https://example.org/catalog/a","https://example.org/de/catalog/a","https://example.org/catalog/b"]
```

Spider reads each `url` element's `loc` first, then its direct XHTML `link` children in document order. The namespace must be `http://www.w3.org/1999/xhtml`. Any prefix works. A link qualifies if `rel="alternate"` and `hreflang` has a nonblank value, including `x-default`. A missing or invalid `href` on a qualifying link fails the import. Sitemap indexes still return only their `loc` URLs.

## Blood API and limits

```blood
let urls = spider.seed_urls("url\nhttps://example.org/catalog/a\n", "csv")?
```

Use `spider.feed_urls(input, base_url)` to supply the original URL of a saved feed. Use `spider.seed_urls(input, "feed")` when the feed itself provides enough information to resolve each link.

Use `spider.sitemap_urls(input, true)` to include language alternates. Passing `false` gives the same result as `spider.seed_urls(input, "sitemap")`. Each selected alternate counts toward the URL limit, including duplicates.

The API accepts the file contents as a string. It requires no filesystem or network capabilities. It returns `ExtractError.Contract` for unknown formats, malformed records or unsupported XML roots and `ExtractError.Value` for invalid URLs. The XML reader rejects inputs containing DTD or entity declaration markers. It never resolves external entities. Input is limited to 2 MiB, 100,000 XML descendants, 128 CSV columns and 1,000 candidate URLs before deduplication. Exceeding these limits returns `ExtractError.Limit`.
