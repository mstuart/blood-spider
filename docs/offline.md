# Export saved pages offline

Use `spider export DIR` to run a new selector or schema against a [streaming journal](journal.md). Spider reads committed pages in discovery order, even if the crawl stopped with links still in the queue. It makes no requests, runs no renderer, and leaves the cookie jar alone. A single `--state` file cannot serve as a journal.

## Extract new fields

Run these commands from the repository root with a built Spider binary. Replace `collection` with the directory you used for `crawl --stream --journal`. Wait for the crawl to release the lock. Keep your schema, stats, and redirected output outside the journal.

```sh
./spider export collection --css h1 --stats requests.json > headings.jsonl
./spider export collection --css 'a[href]' --attr href > links.jsonl
```

Each matching value appears in `data.value` on a separate JSON line. The `source` field identifies the saved page. The second command reads the original link attributes without visiting them.

Choose one output per run. Spider writes JSON Lines to standard output.

| Option                        | Output                                                                    |
| ----------------------------- | ------------------------------------------------------------------------- |
| No selector                   | Each saved page with its URL, HTML, HTTP status, and depth                |
| `--css CSS` or `--xpath PATH` | Matching values using [native selectors](query.md)                        |
| `--schema FILE`               | Records with typed data and field checks                                  |
| `--discover`                  | A [discovery report](discover.md) per page, including pages with no items |
| `--collections`               | [Directories and schedules](collections.md) with nonempty text            |
| `--articles`                  | [Articles](articles.md) with nonempty text                                |

Add `--stats FILE` to inspect [request counts](journal.md#inspect-missing-pages) from the original crawl. A positive `pending` count means Spider still has work queued. Only [resuming the crawl](journal.md#save-and-replay-pages) can fetch those pages.

For lists with menus or filter links, try `spider export collection --collections --filter-controls`. [Compare the output](collections.md#omit-menus-and-filters) before applying this to a large archive.

To check how often a schema works across the saved pages, run [an audit](audit.md) with `spider audit collection --schema fields.json --min-coverage 80`. Replace `fields.json` with your schema path.

## Check the result

Exit code `0` means Spider found results and reported no issues. Pending links alone do not change the exit code. Exit code `1` means no matches, a failed record check, a discovery issue, or a saved child request failure. Inspect any rows and the stats file before using the export. If a key is missing, ambiguous or duplicated, Spider identifies the zero-based saved page on stderr, skips that entire page and continues. The stats file counts original requests. Use an audit for field and key failures.

Exit code `2` indicates an invalid command, a lock conflict, damaged state, or another operational error. Spider checks the manifest and every referenced page before writing the first row. It ignores uncommitted files and verifies each page again as it reads. Later errors can leave partial output. Use a fresh output file per run and follow the [journal recovery guidance](journal.md#recover-an-interrupted-run) if a file is missing or corrupt.

## Read pages in Blood

With Spider as a dependency, add this function to your package to count the bytes of saved HTML. The reader requires only `std.sys.Fs`.

```blood
priv fn saved_html_bytes(dir: str) -> u64 needs { std.sys.Fs } fails { spider.CrawlError } {
    let reader = spider.open_journal(dir)?
    defer spider.JournalReader.close(move reader)
    let total = 0u64
    while reader.next_page()? is .Some(page) {
        total += page.html.len()
    }
    total
}
```

`open_journal` acquires the lock and validates the journal. `reader.next_page()` returns `.None` after the last saved page. Call `reader.stats()` at any time to get a `CrawlStats` report for the entire journal. Keep the deferred close so early returns and errors release the lock. After a read failure, close the reader and reopen it after restoring the journal.
