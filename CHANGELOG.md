# Blood Spider 0.11.0

You can now extract values and resolve links from saved pages without launching a process for every page.

```sh
printf '%s\n' '"<h2>Field Notes</h2>"' '"<p>Other</p>"' | spider batch css h2
printf '%s\n' '{"url":"https://example.org/shop/","html":"<a href=sale>Sale</a>"}' | spider batch links
```

Use [batch CSS, XPath and links](https://github.com/mstuart/blood-spider/blob/v0.11.0/docs/pages/api.md#reuse-one-selector-across-a-batch) for JSON Lines input. You can pass one URL for the whole link stream or a URL with each page. Neither mode contacts the site.

- [Article metadata](https://github.com/mstuart/blood-spider/blob/v0.11.0/docs/articles.md) now includes more Schema.org types, split author names, scholarly citations, Dublin Core and Parse.ly posts.
- [Markdown and XPath](https://github.com/mstuart/blood-spider/blob/v0.11.0/docs/query.md) preserve link titles, literal numbered paragraphs, inline spaces and code examples. Native XPath supports `!=` and negating a single test with `not()`.
- [Feed imports](https://github.com/mstuart/blood-spider/tree/v0.11.0/examples/import) now resolve inherited Atom bases and use RSS permalink GUIDs for items missing links.
- Crawls handle HTML whitespace around destinations, literal robots exclusions and bounded raw deflate. A corrupt zlib checksum still fails.

## Upgrading

Review saved Markdown and metadata before replacing snapshots. The same HTML can now yield a more complete byline or different formatting. Feed imports and page discovery can find additional destinations. Keep your URL filters and crawl limits in place.

[Inspect the five rounds of fixes, fixtures and measurements](https://github.com/mstuart/blood-spider/tree/v0.11.0/benchmarks/iterations). The 102 new checks cover selected regressions. Download `reader.json` for a separate check of the Linux archive's text and exit statuses on 1,333 saved pages.
