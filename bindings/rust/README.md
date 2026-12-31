# Blood Spider for Rust

Requires Rust 1.85+ and a trusted Spider 0.14 executable. Add `blood-spider = { path = "/absolute/path/to/blood-spider/bindings/rust" }` under `[dependencies]` in Cargo.toml. Set `SPIDER_BIN` to the absolute CLI path or put `spider` on PATH.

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

Use `css`, `xpath`, `links`, `article` or `markdown` on an HTML string. Append `_many` and pass a slice of strings to share one subprocess across a batch. Match `Page::Ok`, `Page::Empty` and `Page::Error` to distinguish results. Methods return `std::io::Result`. Extraction is offline.

Run `cargo test --locked` from this directory. See the [integration guide](https://github.com/mstuart/blood-spider/blob/main/docs/integrations.md) for examples and limits.
