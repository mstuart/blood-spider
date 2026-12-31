//! Parse each saved document in full, reusing the compiled selector.
use scraper::{Html, Selector};
use serde_json::json;
use std::io::{self, BufRead, BufWriter, Write};

fn main() -> io::Result<()> {
    let selector = Selector::parse("title").unwrap();
    let mut out = BufWriter::new(io::stdout().lock());
    for line in io::stdin().lock().lines() {
        let html: String = serde_json::from_str(&line?)?;
        let doc = Html::parse_document(&html);
        let values: Vec<_> = doc
            .select(&selector)
            .map(|node| {
                node.text()
                    .collect::<String>()
                    .split_whitespace()
                    .collect::<Vec<_>>()
                    .join(" ")
            })
            .collect();
        writeln!(out, "{}", json!({"ok": true, "values": values}))?;
    }
    out.flush()
}
