# Blood Spider for Rust

Requires Rust 1.85+ and a trusted Spider 0.35 executable. Add `blood-spider = { path = "/absolute/path/to/blood-spider/bindings/rust" }` under `[dependencies]` in Cargo.toml. Set `SPIDER_BIN` to the absolute CLI path or put `spider` on PATH.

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
