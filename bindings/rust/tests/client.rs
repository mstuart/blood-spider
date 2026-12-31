use blood_spider::{Page, Spider};
use std::{
    env,
    io::{ErrorKind, Result},
    time::Duration,
};

const STORY: &str = "<h1>News</h1><article><p>The ferry will leave West Pier at 21:30 on Fridays from July.</p></article>";
const LINKS: &str = "<a href='a'>α</a>\n<a href='a'>b</a><a>skip</a>";

#[test]
fn selectors() -> Result<()> {
    let spider = Spider::default();
    let large = "<a href='x'>a</a>".repeat(1001);
    let pages = [LINKS, &large, ""];
    let expected = vec![
        Page::Ok(vec!["a".into(), "a".into()]),
        Page::Error("limit".into()),
        Page::Ok(vec![]),
    ];
    assert_eq!(spider.css_many(&pages, "a::attr(href)")?, expected);
    assert_eq!(spider.xpath_many(&pages, "//a/@href")?, expected);
    assert_eq!(spider.css(LINKS, "a")?, ["α", "b", "skip"]);
    assert_eq!(spider.xpath(LINKS, "//a/@href")?, ["a", "a"]);
    assert!(spider.css_many(&[], "a")?.is_empty());
    assert_eq!(
        spider.links(LINKS, "https://example.org/news/")?,
        ["https://example.org/news/a"]
    );
    assert_eq!(
        spider.css(&large, "a").unwrap_err().kind(),
        ErrorKind::InvalidData
    );
    Ok(())
}

#[test]
fn readers() -> Result<()> {
    let spider = Spider::default();
    let story = spider.article(STORY)?;
    assert_eq!(story.title, "News");
    assert_eq!(story.blocks, 1);
    assert_eq!(spider.article_many(&["", STORY])?[1], Page::Ok(story));
    assert_eq!(
        spider.markdown_many(&["", "<h1>News</h1>"])?,
        [Page::Empty(String::new()), Page::Ok("# News\n".into())]
    );
    assert_eq!(
        spider.markdown("https://example.invalid/")?,
        "https://example.invalid/\n"
    );
    let text = "hello π ".repeat(20000);
    let expected = format!("{}\n", text.trim_end());
    assert_eq!(
        spider.markdown_many(&[&text, &text])?,
        vec![Page::Ok(expected); 2]
    );
    Ok(())
}

#[test]
fn invalid_inputs() {
    let spider = Spider::default();
    assert!(spider.css("html", "p\0").is_err());
    assert!(spider.css(&"x".repeat(1000000), "[").is_err());
    assert!(spider.markdown(&"\n".repeat(2097152)).is_err());
    assert!(Spider::new("/missing/spider").markdown("x").is_err());
}

#[test]
fn malformed_output_and_timeout() {
    if let Some(path) = env::var_os("SPIDER_BAD_BIN") {
        assert_eq!(
            Spider::new(path).css("x", "a").unwrap_err().kind(),
            ErrorKind::InvalidData
        );
    }
    if let Some(path) = env::var_os("SPIDER_SLOW_BIN") {
        let mut spider = Spider::new(path);
        spider.timeout = Duration::from_millis(50);
        assert_eq!(spider.article("x").unwrap_err().kind(), ErrorKind::TimedOut);
    }
}
