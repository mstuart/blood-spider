# Extract rows from linked detail pages

Use `spider crawl --paginate --detail CSS --schema FILE` when a catalog lists links and each item has its own page. Spider starts at a listing and applies your schema only to the detail pages. A detail page can contain recommendations or a “Next” link without adding more requests.

## Collect book prices

Suppose each listing links to books with `<a class="book" href="/books/atlas">Atlas</a>`. Each book page has a title in `h1` and a numeric price in `.price`. Save this schema as `detail.json`.

```json
{
  "fields": [
    { "name": "title", "css": "h1" },
    { "name": "price", "css": ".price", "type": "number" }
  ]
}
```

Replace the example URL with a listing you have permission to crawl. Choose a new directory for the [journal](journal.md). It stores the URLs and HTML of both listings and details. Keep it private and write the output outside it.

```sh
./spider crawl https://example.org/books --paginate --detail 'a.book' \
  --schema detail.json --depth 2 --limit 50 --stats requests.json \
  --stream --journal books-run > books.jsonl
```

Check `source` for the final book URL and `ok` for the result of the field checks. For a page with `<h1>Atlas</h1><b class="price">12.50</b>`, expect `data` to contain `{"title":"Atlas","price":12.50}`. An invalid number yields a null price, a failed check, and exit code `1`. A run with no rows also exits with `1`.

To get a JSON array instead, omit `--stream` and `--journal books-run` and redirect to a `.json` file. Use `--state FILE` for a single checkpoint with up to 32 MiB of HTML.

## Plan the request budget

The seed is at depth 0. Spider queues at most one next listing first, then the matching detail links in document order. Both kinds of links add one level. With `--depth 2`, Spider can reach books from the first two listings. It can also fetch a third listing at depth 2, where discovery stops. The attempt limit and `--stats` include listings, so a small limit can leave all the books pending.

Select the `a` or `area` element with the `href`. Spider skips inactive links and recognized next and previous controls. If two equally ranked next links lead to different destinations, pagination stops and the current listing can still supply books.

Both roles share the same URL history, origin checks, robots rules, and [link filters](filters.md). The first queued role wins. If a book link points or redirects to a URL already queued as a listing, Spider keeps it as a listing.

The CLI requires both `--paginate` and `--schema` with `--detail`. Omit `--follow`, `--follow-attr`, other extraction modes, and both rolling options.

## Resume or export offline

To continue, repeat the crawl command with `--resume`, the same detail selector, and a higher total limit if needed. Redirect to a fresh file because Spider replays saved details first. You can change the schema to rerun field checks. Changing the detail selector requires a new crawl.

To check or export the committed details without sending requests, run these commands from the same directory.

```sh
./spider audit books-run --schema detail.json --min-coverage 100
./spider export books-run --schema detail.json > saved-books.jsonl
```

The [audit](audit.md) measures coverage across committed detail pages. Check `pending` separately for unfinished requests. Both commands validate every saved page, including the listings.
