# Blood Spider for Rust

Requires Rust 1.85+ and a trusted Spider 0.38 executable. Add `blood-spider = { path = "/absolute/path/to/blood-spider/bindings/rust" }` under `[dependencies]` in Cargo.toml. Set `SPIDER_BIN` to the absolute CLI path or put `spider` on PATH.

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

Use `css`, `xpath`, `links`, `article`, `collection` or `markdown` on an HTML string. Append `_many` and pass a slice of strings to share one subprocess across a batch. Match `Page::Ok`, `Page::Empty` and `Page::Error` to distinguish results. Methods return `std::io::Result`. Extraction is offline.

For saved pages with different base URLs, call `spider.archive_links(&pages)?` with a slice of `blood_spider::ArchivePage { url, html }` values. Each result contains same-origin links or a page error in input order. Spider resolves links offline.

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

## Reuse a worker across batches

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

Calls take `&mut self` and return results in input order. Reviews and page errors leave the worker available for later calls. Call `close()` to finish the stream and verify the cumulative exit status, including earlier reviews and errors. Dropping an open session stops the worker without reporting its exit status.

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
