# Blood Spider for Rust

Requires Rust 1.85+ and a trusted Spider 0.66 executable. Add `blood-spider = { path = "/absolute/path/to/blood-spider/bindings/rust" }` under `[dependencies]` in Cargo.toml. Set `SPIDER_BIN` to the absolute CLI path or put `spider` on PATH.

```rust
use blood_spider::Spider;

fn main() -> std::io::Result<()> {
    let spider = Spider::default();
    assert_eq!(spider.css("<h1>News</h1>", "h1")?, ["News"]);
    for page in spider.markdown_many(&["<p>Hello</p>", ""])? {
        println!("{page:?}");
    }
    Ok(())
}
```

Use `spider.markdown_main(html)?` to omit likely navigation and other surrounding content. For malformed HTML, try `spider.css_repaired(html, "li")?` or `spider.xpath_repaired(html, "//li")?`. Repair can change which duplicate attribute wins. Append `_many` to each method for batches. Empty Markdown produces `Page::Empty`. A selector with no matches produces `Page::Ok` with an empty vector.

To omit likely menus, filters and action links, call `spider.collection_filtered(html)?` or `spider.collection_filtered_many(&pages)?`. Compare a sample with the default output. Filtering can remove a useful link styled as a button.

Use `css`, `xpath`, `links`, `article`, `collection`, `prose`, or `markdown` on an HTML string. Append `_many` and pass a slice of strings to share one subprocess across a batch. Match `Page::Ok`, `Page::Empty` and `Page::Error` to distinguish results. Methods return `std::io::Result`. Extraction is offline.

If a single-page reader or `page.into_value()` returns `Err(error)`, call `blood_spider::page_error(&error)`. It returns a reason such as `Some("limit")` for a rejected page and `None` for a failed process or invalid reply. For typed rows, match `Extraction::Error` directly.

For saved pages with different base URLs, call `spider.archive_links(&pages)?` with a slice of `blood_spider::ArchivePage { url, html }` values. Each result contains same-origin links or a page error in input order. Spider resolves links offline.

## Read prose from saved HTML

Call `spider.prose(html)?` for plain text with one newline between blocks. Use `spider.prose_markdown(html)?` to retain formatting such as emphasis and links. Append `_many` for one batch or `_session` to reuse a worker across calls.

```rust
use blood_spider::Spider;

fn main() -> std::io::Result<()> {
    let html = "<article><p>The ferry leaves the <strong>east pier</strong> every half hour.</p></article>";
    let mut session = Spider::default().prose_markdown_session()?;
    println!("{}", session.prose(html)?);
    println!("{:?}", session.prose_many(&["", html])?);
    session.close()
}
```

The first call wraps `east pier` in `**`. The batch keeps the empty page as `Page::Empty`. A rejected page produces `Page::Error`. Both session formats use `prose` and `prose_many`. Call `close()` to verify the worker's final status.

### Read pages larger than 2 MiB

Check that `spider --help` lists `--large-file` for your batch command. Call `spider.large_file()` to use the higher limit with article, collection, Markdown, or prose readers. The same methods work on this view, including `spider.large_file().collection_filtered_many(&pages)?` and `spider.large_file().prose_markdown_session()?`. The original `spider` keeps its 2 MiB limit.

Each JSON-encoded HTML string must still fit in 4 MiB including quotes and escapes. A call can contain at most 1,000 pages and 16 MiB including line endings. The client rejects oversized input before sending any pages.

## Stream live pages

Call `crawl_pages` to start one `spider crawl --stream` process. This method makes network requests. Supply a trusted HTTP or HTTPS URL you have permission to crawl. Use an ASCII hostname (Punycode for internationalized names) or an IP address, omit credentials, and keep the URL within 8,192 UTF-8 bytes. By default, HTTPS requires curl 8.4 or later.

For IPv4, use four decimal numbers without leading zeros, as in `127.0.0.1`. The client rejects shorthand such as `127.1` before starting Spider.

Replace the example URL with a catalog that links to products through `a.product`.

```rust
use blood_spider::{CrawlOptions, Spider};

fn main() -> std::io::Result<()> {
    let url = "https://example.org/catalog/";
    let options = CrawlOptions { follow: Some("a.product"), depth: 1, limit: 25 };
    let spider = Spider::default();
    let client = spider.with_request_timeout_ms(5000);
    for page in client.crawl_pages(url, options)? {
        let page = page?;
        println!("{} {} {} {}", page.depth, page.status, page.url, page.html.len());
    }
    Ok(())
}
```

The iterator yields a `CrawlPage` for the seed at depth 0, then each accepted product page at depth 1 in discovery order. Each line prints the depth, HTTP status, final URL, and decoded HTML size in bytes. The CLI enforces same-origin navigation, robots rules, and deduplication.

`CrawlOptions::default()` follows links on `a` and `area` elements to depth 2, with a limit of 50 page attempts including the seed. You can set `follow` to a CSS selector of up to 512 UTF-8 bytes, `depth` to 0 through 32, and `limit` to 1 through 1,000.

The example gives each native request five seconds. `with_request_timeout_ms` returns a borrowed `CrawlClient` for page, article and collection streams, including the `*_with_schedule` methods. For pooled HTTPS, call it on the client returned by `with_https_pool`. Values outside 1 to 120,000 milliseconds fail with `InvalidInput` before startup. Calling the original client directly omits `--timeout-ms` and keeps the CLI default of 15 seconds.

Several requests, retries and delays can occur between stream results. Allow enough time for them when setting `Spider::timeout`.

Exhaust the `CrawlStream` and check each result with `?` to catch a nonzero exit even after the last page. A malformed reply or timeout also returns an I/O error and ends the stream. Each `next()` gets its own `Spider::timeout` (30 seconds by default), including the final wait for process exit. Time spent processing a page doesn't count. Rust reads one bounded record at a time, with up to 2 MiB of HTML per page and 1 MiB of diagnostics per crawl.

Breaking out of the loop above drops the stream, cancels the remaining crawl, and waits for the CLI to stop. If you iterate by mutable reference, call `pages.close()` or drop the stream to cancel. Early cancellation skips the final status check. On Windows, an HTTPS request already running in curl can continue until its own deadline.

## Stream articles and collections

Use `crawl_articles` for stories or `crawl_collections` for directories and schedules. Each call starts a separate crawl. Spider follows links on pages it skips, so the first result can come from a linked page. Each `CrawlArticle` or `CrawlCollection` includes the final URL in `source`. The publisher's `article.canonical` can differ from that URL.

From the repository root, serve the sample pages with `python3 -m http.server 8765 --bind 127.0.0.1 --directory examples`. In another terminal, run this example with the Rust client.

```rust
use blood_spider::{CrawlOptions, Spider};

fn main() -> std::io::Result<()> {
    let spider = Spider::default();
    let options = CrawlOptions { depth: 0, ..Default::default() };
    let story = "http://127.0.0.1:8765/article.html";
    for item in spider.crawl_articles(story, options)? {
        let item = item?;
        println!("{} {}", item.source, item.article.title);
    }

    let catalog = "http://127.0.0.1:8765/catalog-controls.html";
    for item in spider.crawl_collections(catalog, options, true)? {
        let item = item?;
        println!("{}\n{}", item.source, item.collection.text);
    }
    Ok(())
}
```

The first loop prints the ferry announcement's URL and title. The second prints the catalog URL, heading, and two book titles. Pass `false` to keep controls such as "Sort by price". Filtering affects the extracted text only.

Both streams omit empty results. If no page yields text, the CLI exits with code 1 and the iterator returns an I/O error. Keep checking each result through the end, even after receiving valid records.

To [schedule requests](#schedule-live-requests), use `crawl_articles_with_schedule(url, options, schedule)` or `crawl_collections_with_schedule(url, options, schedule, filter_controls)`. Both readers also work with `with_https_pool`.

## Schedule live requests

Use `crawl_pages_with_schedule` when a slow page keeps other requests waiting. Check that `spider --help` lists `--rolling`. Run this example against a local HTTP site that permits concurrent requests without a delay. Replace the URL with your server's address.

```rust
use blood_spider::{CrawlOptions, CrawlSchedule, Spider};

fn main() -> std::io::Result<()> {
    let url = "http://127.0.0.1:8000/";
    let options = CrawlOptions { depth: 1, ..Default::default() };
    let schedule = CrawlSchedule {
        jobs: 4,
        delay_ms: 0,
        retries: 0,
        window: Some(16),
        rolling: true,
        ..Default::default()
    };
    for page in Spider::default().crawl_pages_with_schedule(url, options, schedule)? {
        println!("{}", page?.url);
    }
    Ok(())
}
```

The loop prints the seed URL first, then linked URLs in discovery order. Up to four requests can run at once. A positive robots crawl delay forces one request at a time. Read the stream to the end because a later error can leave you with partial results.

`crawl_pages` and `CrawlSchedule::default()` use 2 jobs, a 250 ms delay, 2 retries, and no window. Set `jobs` to 1 through 16, `delay_ms` to 0 through 60,000, and `retries` to 0 through 5. Every window requires zero delay and zero retries. Invalid schedules return `std::io::ErrorKind::InvalidInput` before the CLI starts.

| Protocol | Fixed window | `rolling` | `rolling_per_worker` |
| --- | --- | --- | --- |
| HTTP | `jobs` through 16 | `jobs` through 16 | `jobs` through 16 |
| HTTPS with helper | `jobs` through 64 | `jobs` through 64 | Unsupported |

Choose at most one [rolling mode](https://github.com/mstuart/blood-spider/blob/main/docs/rolling.md). Both require a window. For HTTP, `rolling` shares connections and `rolling_per_worker` lets each worker keep its own connection. Leave both flags false to wait for the full window before receiving its pages.

Every HTTPS window requires a matching [HTTPS helper](https://github.com/mstuart/blood-spider/blob/main/docs/https.md). It runs with your permissions, so never accept its path from request data or pages. In the example, use an HTTPS URL and replace `Spider::default()` with `Spider::default().with_https_pool("/usr/local/bin/spider-pool")` using your trusted local path. The configured client skips the helper on HTTP.

## Read embedded JSON-LD

These methods require a CLI that lists `batch jsonld` in `spider --help`. Use `jsonld` for one saved HTML string or `jsonld_many` for a batch. Pass `Some("Offer")` to include matching objects inside other objects. Use `None` for root objects and graph members.

```rust
use blood_spider::{JsonLdPage, Spider};

fn main() -> std::io::Result<()> {
    let html = r#"<script type="application/ld+json">{"offers":{"@type":"Offer","price":9.25}}</script>"#;
    let partial = format!(r#"<script type="application/ld+json">bad</script>{html}"#);
    for page in Spider::default().jsonld_many(&[html, &partial], Some("Offer"))? {
        match page {
            JsonLdPage::Ok(report) => println!("{}", report.items[0].pointer),
            JsonLdPage::Review(report) => eprintln!("{:?}", report.issues),
            JsonLdPage::Error(reason) => eprintln!("{reason}"),
        }
    }
    Ok(())
}
```

Both reports contain an offer at `/offers`. The second returns `JsonLdPage::Review` with an `invalid_json` issue for script 1. A page without matches also returns `Review`. Check `report.issues` before importing values. Each item's `value` is a map of `serde_json::Value` entries. Large numbers and fractions can lose precision.

### Preserve numeric precision

Use `jsonld_lines` to keep the original digits of prices and identifiers. It returns one validated CLI reply per page in input order, without the line ending.

```rust
use blood_spider::Spider;

fn main() -> std::io::Result<()> {
    let html = r#"<script type="application/ld+json">{"@type":"Offer","price":9.2500,"sku":12345678901234567890}</script>"#;
    let lines = Spider::default().jsonld_lines(&[html], Some("Offer"))?;
    println!("{}", lines[0]);
    Ok(())
}
```

Keep the full line to preserve `9.2500` and `12345678901234567890`. If you need to calculate with the values, use a parser that supports the required precision. Each line contains `ok` and either `jsonld` or `error`. Check `jsonld.issues` on partial reports. Invalid replies and an inconsistent process exit status fail the whole call.

## Reuse a JSON-LD worker

When saved articles arrive in batches, choose a type once for the session. The first batch below prints `/story` for a complete report and `invalid_json` for a broken script. The next call prints `/story` again.

```rust
use blood_spider::{JsonLdPage, Spider};

fn main() -> std::io::Result<()> {
    let html = r#"<script type="application/ld+json">{"story":{"@type":"NewsArticle","headline":"Ferry returns"}}</script>"#;
    let partial = format!(r#"<script type="application/ld+json">bad</script>{html}"#);
    let mut session = Spider::default().jsonld_session(Some("NewsArticle"))?;
    for page in session.jsonld_many(&[html, &partial])? {
        match page {
            JsonLdPage::Ok(report) => println!("{}", report.items[0].pointer),
            JsonLdPage::Review(report) => {
                for issue in report.issues {
                    println!("{}", issue.reason);
                }
            }
            JsonLdPage::Error(reason) => println!("{reason}"),
        }
    }
    println!("{}", session.jsonld(html)?.items[0].pointer);
    session.close()
}
```

Use `session.jsonld_lines(&pages)?` on the same worker to preserve numeric tokens. Page rejections leave the worker available. A timeout or invalid reply ends the session. Call `close()` to check the exit status across all calls.

## Reuse a Markdown worker

Open one worker when saved pages arrive in batches. The first call below produces `# Routes` and a newline. The second returns two results, one with `Bay` and one with empty Markdown.

```rust
use blood_spider::Spider;

fn main() -> std::io::Result<()> {
    let spider = Spider::default();
    let mut session = spider.markdown_main_session()?;
    println!("{}", session.markdown("<nav>Menu</nav><main><h1>Routes</h1></main>")?);
    println!("{:?}", session.markdown_many(&["<p>Bay</p>", "<nav>Menu</nav>"])?);
    session.close()
}
```

Call `markdown_session()?` to include the menu. Close the worker to check its final status.

## Read a mixed layout

Try Spider's experimental `--focus` mode when a page mixes instructions and tables with recommendations. The built-in layout model selects content blocks offline.

Run this example from the repository root with `SPIDER_BIN` set to the CLI path. Both readers keep the boarding table. On this page, only `markdown_main` includes the "More trips" links.

```rust
use blood_spider::{Page, Spider};

fn main() -> std::io::Result<()> {
    let html = std::fs::read_to_string("examples/harbor-guide.html")?;
    let spider = Spider::default();
    println!("{}", spider.markdown_main(&html)?);

    let mut session = spider.markdown_focus_session()?;
    for page in session.markdown_many(&[&html, ""])? {
        match page {
            Page::Ok(text) => println!("{text}"),
            Page::Empty(_) => println!("Empty Markdown"),
            Page::Error(reason) => println!("Rejected {reason}"),
        }
    }
    session.close()
}
```

Use `spider.markdown_focus(&html)?` for one page or `spider.markdown_focus_many(&pages)?` for one batch. The model can omit image labels or words within a sentence. Use a selector for values your application needs.

## Reuse a link resolver

For several batches of saved pages, open an archive session. The same offline worker resolves each relative link against that page's original URL.

```rust
use blood_spider::{ArchivePage, Spider};

fn main() -> std::io::Result<()> {
    let html = "<a href='next'>Next</a>";
    let mut session = Spider::default().archive_session()?;
    println!("{:?}", session.links(html, "https://example.org/docs/")?);
    let pages = [ArchivePage { url: "https://example.net/news/", html }];
    for page in session.archive_links(&pages)? {
        println!("{page:?}");
    }
    session.close()
}
```

The first call resolves `https://example.org/docs/next` and the second resolves `https://example.net/news/next`. An invalid URL produces a page error in a batch and leaves the worker usable. Send one batch at a time, with at most 1,000 pages and 16 MiB of encoded input per call. Closing the session checks the exit status against all replies.

## Extract checked rows

Pass a trusted local schema to `extract` or `extract_many`. The second form keeps the input order and reuses the same schema across pages. Run this example from the repository root.

```rust
use blood_spider::{Extraction, Rule, Spider};

fn main() -> std::io::Result<()> {
    let html = std::fs::read_to_string("examples/original.html")?;
    let pages = Spider::default().extract_many(&[&html, ""], Rule::Schema("examples/product.json"))?;
    for page in pages {
        match page {
            Extraction::Ok(rows) => {
                for row in rows {
                    println!("{} costs {}", row.key, row.data["price"]);
                }
            }
            Extraction::Review(rows) => {
                for row in rows.iter().filter(|row| !row.ok) {
                    eprintln!("Check {} {:?}", row.key, row.status);
                }
            }
            Extraction::Error(reason) => eprintln!("Page rejected ({reason:?})"),
        }
    }
    Ok(())
}
```

Use `Rule::Baseline("saved.json")` for strict checks against a recorded baseline. To accept a verified replacement, pass `Rule::Recover("saved.json", 75)` with a threshold from 75 to 100. Both modes leave the baseline unchanged.

`row.data` contains JSON strings, numbers, booleans and nulls. `FieldStatus::Ok` and `FieldStatus::Recovered` identify published values. An optional field can be `FieldStatus::Absent` with a null value. `FieldStatus::Review(reason)` also has a null value and sends the page to review. You can still inspect the other rows and fields.

`extract(html, rule)` returns a single `Extraction`. A page error such as `ExtractError::NoRows` affects that page alone. Invalid options, process failures, timeouts and malformed replies fail the whole call with an I/O error.

### Keep exact prices and identifiers

`extract_lines` returns one validated JSON reply per page in input order, without the line ending. It preserves trailing zeros, large integers and exponent spellings. Typed extraction uses `serde_json::Value`, which can round fractional prices or reject numbers outside its range.

```rust
use blood_spider::{Rule, Spider};

fn main() -> std::io::Result<()> {
    let html = std::fs::read_to_string("examples/original.html")?;
    let rule = Rule::Schema("examples/product.json");
    let lines = Spider::default().extract_lines(&[&html, ""], rule)?;
    assert!(lines[0].contains(r#""price":29.00"#));
    assert_eq!(lines[1], r#"{"ok":false,"error":"no_rows"}"#);
    Ok(())
}
```

A rejected page has an `error`. When `ok` is false and the reply contains `rows`, inspect each row’s `status` before using its values. For calculations, parse the original number with a decimal type that supports the precision you need.

## Reuse a worker across batches

Point `SPIDER_BIN` at the CLI itself, or use `exec` in a shell wrapper. When an offline call times out on POSIX, Rust stops the worker's process group while it still owns the process ID. A helper that leaves the group or keeps a pipe open after the wrapper has been reaped can survive. On Windows only the direct child is stopped.

Use an `ExtractSession` when pages arrive over time. Choose the same `Rule` you would pass to `extract_many`. Each session runs one local `spider batch extract` process and loads that file once. To pick up a replacement file or change recovery settings, close the session and open another.

```rust
use blood_spider::{ExtractError, Extraction, Rule, Spider};

fn main() -> std::io::Result<()> {
    let html = std::fs::read_to_string("examples/original.html")?;
    let mut session = Spider::default().extract_session(Rule::Schema("examples/product.json"))?;
    let first = session.extract(&html)?;
    let more = session.extract_many(&["", &html])?;
    session.close()?;

    assert!(matches!(first, Extraction::Ok(_)));
    assert_eq!(more[0], Extraction::Error(ExtractError::NoRows));
    assert_eq!(more[1], first);
    Ok(())
}
```

Use `session.extract_lines(&pages)?` on the same worker to preserve numeric tokens. You can mix it with `extract` and `extract_many`. Calls take `&mut self` and return results in input order. Reviews and page errors leave the worker available for later calls. Call `close()` to finish the stream and verify the cumulative exit status, including earlier reviews and errors. Dropping an open session stops the worker without reporting its exit status.

- Each call accepts up to 1,000 pages, 4 MiB per encoded JSON string and 16 MiB total including line endings. Spider still applies the 2 MiB HTML limit per page. A local input validation failure sends nothing and leaves the session usable.
- The client buffers up to 64 MiB of stdout per call and accepts up to 16 KiB of diagnostics over the worker's lifetime. The configured timeout (30 seconds by default) applies separately to each exchange and to shutdown. Idle time between calls does not count.
- The CLI has no startup acknowledgment. A missing or invalid rule file can surface on the first call or on close. A timeout, malformed reply or process failure ends the session. The client never restarts the process or resends a page automatically.

## Check several approved layouts

Follow the [layout guide](https://github.com/mstuart/blood-spider/blob/main/docs/memory.md) to record and approve the two example layouts. Replace `layouts.json` with the path to that trusted memory file. Choose exactly one schema, baseline or memory file per call.

```rust
use blood_spider::{Extraction, Rule, Spider};

fn main() -> std::io::Result<()> {
    let html = std::fs::read_to_string("examples/memory/changed.html")?;
    let pages = Spider::default().extract_many(&[&html], Rule::RecoverMemory("layouts.json", 88))?;
    if let Extraction::Ok(rows) = &pages[0] {
        assert_eq!(rows[0].data["price"], 14);
        assert_eq!(rows[1].data["price"], 19);
    }
    Ok(())
}
```

Use `Rule::Memory("layouts.json")` for strict review. The first price stays null with `FieldStatus::Review("candidate".into())`. Use `Rule::RecoverMemory` with a threshold from 75 to 100 to accept verified replacements. Both modes leave the file unchanged.

Run `cargo test --locked` from this directory. See the [integration guide](https://github.com/mstuart/blood-spider/blob/main/docs/integrations.md) for examples and limits.
