# Filter links before crawling

Use `--allow-path`, `--deny-path`, and `--drop-query` on `spider crawl` to choose which links enter the queue. Paths you exclude and duplicate URLs consume no page attempts.

Replace the example URL with a site you have permission to crawl. This command starts at the home page, follows links under two sections, skips private documentation, and drops two tracking keys.

```sh
./spider crawl https://example.com/ --depth 2 --limit 50 \
  --allow-path /docs/ --allow-path /guides/ --deny-path /docs/private/ \
  --drop-query utm_source --drop-query utm_campaign --stream --css h1
```

The explicit seed keeps its path and query. Spider applies the filters to links, pagination targets, and redirect destinations, including redirects from the seed. A blocked seed redirect stops the crawl. Redirects from child pages can consume a page attempt before Spider knows the destination.

## Follow a custom attribute

If a product card uses `<a class="product" data-url="/products/42">`, choose the attribute that holds the destination.

```sh
./spider crawl https://example.org/ --depth 1 --limit 20 \
  --follow 'a.product' --follow-attr data-url
```

Spider ignores matching elements without `data-url`, even when they have an `href`. It resolves relative links against the page or its first HTML base URL and still applies same-origin, robots, `nofollow` and path rules. Supply the same selector and attribute on resume. Omit `--paginate` here because it has its own next-link rules.

In Blood, set `CrawlOptions.follow` and `CrawlOptions.filters.follow_attr`. For a job seed or the pipeline's `crawl` object, use `{"follow":"a.product","follow_attr":"data-url"}`. Attribute names allow up to 128 ASCII letters, digits, underscores, dots and hyphens, starting with a letter or underscore.

## Match paths

Path prefixes are case-sensitive. With no allow list, every path is eligible. Otherwise a path must match at least one allowed prefix. A denied prefix always wins. A prefix of `/docs` matches both `/docs` and `/docstore`. Use `/docs/` to select only its descendants.

Use canonical URL paths beginning with a single `/`. Omit query strings, fragments, spaces, wildcards, and dot segments. For non-ASCII characters or spaces, use uppercase percent escapes. As with robots rules, Spider compares escaped unreserved characters as literals, so `/docs/%70rivate/` matches `/docs/private/`. An escaped slash stays distinct from a literal slash.

Spider trims surrounding HTML whitespace from the first base URL and from link attributes, including custom attributes and pagination links. A line break around a URL is fine. A line break inside the URL makes the link invalid.

The [usual crawl rules](pages/guide.md#crawl-one-origin) still apply. Spider resolves relative links, enforces the original scheme, host, and port, and honors robots exclusions. Filters do not change which link wins a pagination tie. Spider compares next links after removing the requested query keys. Two controls that differ only in those keys can select the same next page. Different destinations at the same priority still stop pagination.

## Check literal symbols in robots rules

In `robots.txt`, `Disallow: /price%24` excludes both `/price$` and `/price%24`. A rule such as `Disallow: /list?x=%2A$` matches the literal value `*` or `%2A` at the end of the query. An unescaped `*` in the rule remains a wildcard. Spider checks this additional spelling for exclusions only. It sends the original URL spelling unless you remove query keys.

## Remove query keys

Each `--drop-query` value matches a whole, case-sensitive key before the first `=` in an `&`-separated field. Spider removes every occurrence, including bare keys. It preserves the order, empty fields, duplicate keys, plus signs, and escapes of the remaining fields. A key like `%72ef` stays distinct from `ref`.

With `--drop-query ref`, both of these links produce one request for `/docs/a?x=a+b&x=a%20b`.

```text
/docs/a?ref=first&x=a+b&x=a%20b
/docs/a?x=a+b&ref&x=a%20b&ref=last
```

Spider checks robots rules against both the original and cleaned URL. Removing a parameter can change what the server returns. Keep keys that affect pagination, content selection, or request signatures.

## Resume with the same rules

Use up to 16 distinct entries per option. Each path prefix can contain up to 256 bytes. Keys can contain up to 64 ASCII letters, digits, periods, underscores, tildes, or hyphens.

Repeat each list in the same order when resuming with `--state` or a [streaming journal](journal.md). Spider saves the original link when a query changes so it can check updated robots rules on resume. Treat checkpoint files as private even when you remove sensitive keys from requests. Existing checkpoints without filters resume with the defaults.

## Configure a Blood crawler

Set `CrawlOptions.filters` before opening a crawl. The following options use the same rules as the CLI example.

```blood
let opts = spider.CrawlOptions {
    depth: 2, limit: 50,
    filters: spider.UrlFilters {
        allow: ["/docs/", "/guides/"],
        deny: ["/docs/private/"],
        drop_query: ["utm_source", "utm_campaign"]
    }
}
let stream = spider.open_crawl(url, opts)?
while spider.next_page(mut stream)? is .Some(page) {
    std.sys.Stdio.eprintln(page.url)
}
```
