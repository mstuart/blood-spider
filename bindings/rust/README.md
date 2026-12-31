# Blood Spider for Rust

Requires Rust 1.85+ and a trusted Spider 0.20 executable. Add `blood-spider = { path = "/absolute/path/to/blood-spider/bindings/rust" }` under `[dependencies]` in Cargo.toml. Set `SPIDER_BIN` to the absolute CLI path or put `spider` on PATH.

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

To omit likely menus, filters and action links, call `spider.collection_filtered(html)?` or `spider.collection_filtered_many(&pages)?`. Compare a sample with the default output. Filtering can remove a useful link styled as a button.

Use `css`, `xpath`, `links`, `article`, `collection` or `markdown` on an HTML string. Append `_many` and pass a slice of strings to share one subprocess across a batch. Match `Page::Ok`, `Page::Empty` and `Page::Error` to distinguish results. Methods return `std::io::Result`. Extraction is offline.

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
