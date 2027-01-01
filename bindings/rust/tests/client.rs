use blood_spider::{ArchivePage, Page, Spider};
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
    let rejected = spider.css(&large, "a").unwrap_err();
    assert_eq!(rejected.kind(), ErrorKind::InvalidData);
    assert_eq!(rejected.to_string(), "Spider rejected the page (limit)");
    assert_eq!(blood_spider::page_error(&rejected), Some("limit"));
    Ok(())
}

#[test]
fn archive_links() -> Result<()> {
    let spider = Spider::default();
    let html = "<a href=\"next#top\">東京</a>\n<a href=\"next\">again</a><a href=\"https://a.test/special\">A</a>";
    let pages = [
        ArchivePage {
            url: "https://a.test/docs/",
            html,
        },
        ArchivePage {
            url: "offline",
            html,
        },
        ArchivePage {
            url: "https://b.test/news/",
            html,
        },
        ArchivePage {
            url: "https://b.test/",
            html: "",
        },
    ];
    assert_eq!(
        spider.archive_links(&pages)?,
        vec![
            Page::Ok(vec![
                "https://a.test/docs/next".into(),
                "https://a.test/special".into()
            ]),
            Page::Error("invalid_url".into()),
            Page::Ok(vec!["https://b.test/news/next".into()]),
            Page::Ok(vec![]),
        ]
    );
    assert!(spider.archive_links(&[])?.is_empty());
    let large = "x".repeat(4 * 1024 * 1024 - 2);
    let oversized = ArchivePage {
        html: &large,
        ..pages[0]
    };
    assert_eq!(
        spider.archive_links(&[oversized]).unwrap_err().kind(),
        ErrorKind::InvalidInput
    );
    Ok(())
}

#[test]
fn repaired_selectors() -> Result<()> {
    let spider = Spider::default();
    let html = "<li data-id=A data-id=B>Oak";
    let large = "<li data-id=x>Hi</li>".repeat(1001);
    let css = "li::attr(data-id)";
    let xpath = "//li/@data-id";
    assert_eq!(spider.css(html, css)?, ["B"]);
    assert_eq!(spider.xpath(html, xpath)?, ["B"]);
    assert_eq!(spider.css_repaired(html, css)?, ["A"]);
    assert_eq!(spider.xpath_repaired(html, xpath)?, ["A"]);
    let pages = ["", &large, html];
    let expected = vec![
        Page::Ok(vec![]),
        Page::Error("limit".into()),
        Page::Ok(vec!["A".into()]),
    ];
    assert_eq!(spider.css_repaired_many(&pages, css)?, expected);
    assert_eq!(spider.xpath_repaired_many(&pages, xpath)?, expected);
    assert_eq!(
        spider.css_repaired(&large, css).unwrap_err().kind(),
        ErrorKind::InvalidData
    );
    for bad in [" ", "a\0", "--repair-html"] {
        assert_eq!(
            spider.css_repaired_many(&[], bad).unwrap_err().kind(),
            ErrorKind::InvalidInput
        );
        assert_eq!(
            spider.xpath_repaired(html, bad).unwrap_err().kind(),
            ErrorKind::InvalidInput
        );
    }
    Ok(())
}

#[test]
fn main_markdown() -> Result<()> {
    let spider = Spider::default();
    let nav = "<nav>Home</nav>";
    let html = "<nav>Home</nav><main><h1>News</h1></main>";
    let deep = "<div>".repeat(1025);
    assert_eq!(spider.markdown(html)?, "Home\n\n# News\n");
    assert_eq!(spider.markdown_main(html)?, "# News\n");
    assert_eq!(spider.markdown_main(nav)?, "");
    assert_eq!(
        spider.markdown_main_many(&[nav, &deep, html])?,
        vec![
            Page::Empty(String::new()),
            Page::Error("limit".into()),
            Page::Ok("# News\n".into())
        ]
    );
    assert_eq!(
        spider.markdown_main(&deep).unwrap_err().kind(),
        ErrorKind::InvalidData
    );
    Ok(())
}

#[test]
fn collections() -> Result<()> {
    use blood_spider::{Collection, CollectionRegion};
    let spider = Spider::default();
    let html = "<nav>Home</nav><main><ul><li><a>北</a></li><li>West</li></ul></main>";
    let listing = spider.collection(html)?;
    assert_eq!(listing.region, CollectionRegion::Main);
    assert_eq!(listing.text, "北\n\nWest");
    assert_eq!(listing.blocks, 2);
    let deep = "<div>".repeat(1025);
    assert_eq!(
        spider.collection_many(&["<nav>Home</nav>", &deep, "<p>East</p>", html])?,
        vec![
            Page::Empty(Collection {
                text: String::new(),
                blocks: 0,
                region: CollectionRegion::Document,
            }),
            Page::Error("limit".into()),
            Page::Ok(Collection {
                text: "East".into(),
                blocks: 1,
                region: CollectionRegion::Document,
            }),
            Page::Ok(listing),
        ]
    );
    Ok(())
}

#[test]
fn filtered_collections() -> Result<()> {
    use blood_spider::{Collection, CollectionRegion};
    let spider = Spider::default();
    let html =
        "<main><div class='filter-options'>Sizes</div><ul><li>North</li><li>North</li></ul></main>";
    let kept = Collection {
        text: "North\n\nNorth".into(),
        blocks: 2,
        region: CollectionRegion::Main,
    };
    assert_eq!(spider.collection(html)?.text, "Sizes\n\nNorth\n\nNorth");
    assert_eq!(spider.collection_filtered(html)?, kept);
    assert_eq!(
        spider.collection_filtered_many(&["", html])?,
        vec![
            Page::Empty(Collection {
                text: String::new(),
                blocks: 0,
                region: CollectionRegion::Document,
            }),
            Page::Ok(kept),
        ]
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
    let failed = spider.css(&"x".repeat(1000000), "[").unwrap_err();
    assert_eq!(blood_spider::page_error(&failed), None);
    assert!(spider.markdown(&"\n".repeat(2097152)).is_err());
    assert!(Spider::new("/missing/spider").markdown("x").is_err());
}

#[test]
fn malformed_output_and_timeout() {
    if let Some(path) = env::var_os("SPIDER_BAD_BIN") {
        let mut bad = Spider::new(path);
        assert_eq!(
            bad.css("x", "a").unwrap_err().kind(),
            ErrorKind::InvalidData
        );
        for page in [
            "overcount",
            "undercount",
            "region",
            "empty-ok",
            "nonempty-failed",
            "empty-main",
            "empty-block",
            "single-lf",
        ] {
            let err = bad.collection(page).unwrap_err();
            assert_eq!(err.kind(), ErrorKind::InvalidData, "{page}");
            assert!(
                err.to_string().contains("invalid collection reply"),
                "{page}"
            );
        }
        let err = bad.collection_filtered("overcount").unwrap_err();
        assert!(err.to_string().contains("invalid collection reply"));
        let err = bad.css("newline-flood", "a").unwrap_err();
        assert!(err.to_string().contains("newline-terminated"));
        bad.timeout = Duration::from_millis(500);
        assert_eq!(
            bad.css("held-open", "a").unwrap_err().kind(),
            ErrorKind::TimedOut
        );
    }
    if let Some(path) = env::var_os("SPIDER_SLOW_BIN") {
        let mut spider = Spider::new(path);
        spider.timeout = Duration::from_millis(50);
        assert_eq!(spider.article("x").unwrap_err().kind(), ErrorKind::TimedOut);
    }
}

#[test]
fn unrequested_recovery_ends_session() -> Result<()> {
    use blood_spider::{Extraction, Rule};
    let Some(path) = env::var_os("SPIDER_BAD_BIN") else {
        return Ok(());
    };
    let bad = Spider::new(path);
    for rule in [
        Rule::Schema("s"),
        Rule::Baseline("b"),
        Rule::Memory("--recover-at"),
    ] {
        let error = bad.extract("changed", rule).unwrap_err();
        assert_eq!(error.kind(), ErrorKind::InvalidData);
        let mut session = bad.extract_session(rule)?;
        assert!(matches!(session.extract("old")?, Extraction::Ok(_)));
        let error = session.extract("changed").unwrap_err();
        assert_eq!(error.kind(), ErrorKind::InvalidData);
        let error = session.extract("old").unwrap_err();
        assert_eq!(error.kind(), ErrorKind::BrokenPipe);
    }
    Ok(())
}

#[test]
fn checked_records() -> Result<()> {
    use blood_spider::{ExtractError, Extraction, FieldStatus, Rule};
    use std::{fs, process::Command};
    let spider = Spider::default();
    let dir = env::temp_dir().join(format!("spider client {}", std::process::id()));
    fs::create_dir(&dir)?;
    let schema = dir.join("fields.json");
    let baseline = dir.join("baseline.json");
    let source = dir.join("original.html");
    fs::write(
        &schema,
        r#"{"rows":"article","key":"sku","fields":[
        {"name":"sku","css":":scope","attr":"data-sku"},
        {"name":"title","css":"h1"},
        {"name":"price","css":".price","witness":"[itemprop=price]","type":"number"},
        {"name":"sale","css":".sale","type":"boolean","required":false}
    ]}"#,
    )?;
    let original = r#"<article data-sku="FN-01"><h1>Field Notes</h1><span class="price" itemprop="price">29.00</span></article>"#;
    let moved = r#"<article data-sku="FN-01"><h1>Field Notes</h1><div><strong class="total" itemprop="price">31.50</strong></div></article>"#;
    let duplicate = original.repeat(2);
    let invalid = original
        .replace("29.00", "unknown")
        .replace("FN-01", "FN-02");
    let mixed = format!("{original}{invalid}");
    let results =
        spider.extract_many(&[original, "", &duplicate, &mixed], Rule::Schema(&schema))?;
    let Extraction::Ok(rows) = &results[0] else {
        panic!("{results:?}")
    };
    assert_eq!(rows[0].key, "FN-01");
    assert_eq!(rows[0].data["price"], 29.0);
    assert_eq!(rows[0].status["sale"], FieldStatus::Absent);
    assert!(rows[0].data["sale"].is_null());
    assert_eq!(results[1], Extraction::Error(ExtractError::NoRows));
    assert_eq!(results[2], Extraction::Error(ExtractError::InvalidKey));
    let Extraction::Review(rows) = &results[3] else {
        panic!("{results:?}")
    };
    assert!(rows[0].ok && !rows[1].ok);
    assert_eq!(rows[1].data["title"], "Field Notes");
    assert!(rows[1].data["price"].is_null());
    assert!(matches!(rows[1].status["price"], FieldStatus::Review(_)));
    let mut session = spider.extract_session(Rule::Schema(&schema))?;
    assert!(session.extract_many(&[])?.is_empty());
    assert_eq!(session.extract(original)?, results[0]);
    // The running process has already prepared the original schema.
    let saved = fs::read(&schema)?;
    fs::write(&schema, r#"{"fields":[{"name":"other","css":"h1"}]}"#)?;
    assert_ne!(spider.extract(original, Rule::Schema(&schema))?, results[0]);
    assert_eq!(
        session.extract_many(&["", &duplicate, &mixed])?,
        results[1..]
    );
    assert_eq!(session.extract(original)?, results[0]);
    session.close()?;
    fs::write(&schema, saved)?;
    fs::write(&source, original)?;
    assert!(Command::new(&spider.binary)
        .arg("record")
        .arg(&source)
        .arg("--schema")
        .arg(&schema)
        .arg("--output")
        .arg(&baseline)
        .status()?
        .success());
    let before = fs::read(&baseline)?;
    let strict = spider.extract(moved, Rule::Baseline(&baseline))?;
    let mut session = spider.extract_session(Rule::Baseline(&baseline))?;
    assert_eq!(session.extract(moved)?, strict);
    session.close()?;
    let Extraction::Review(rows) = strict else {
        panic!("{strict:?}")
    };
    assert!(rows[0].data["price"].is_null());
    let recovered = spider.extract(moved, Rule::Recover(&baseline, 75))?;
    let mut session = spider.extract_session(Rule::Recover(&baseline, 75))?;
    assert_eq!(session.extract(moved)?, recovered);
    let lines = spider.extract_lines(&[moved], Rule::Recover(&baseline, 75))?;
    assert!(lines[0].contains(r#""price":31.50"#));
    assert_eq!(session.extract_lines(&[moved])?, lines);
    session.close()?;
    let Extraction::Ok(rows) = recovered else {
        panic!("{recovered:?}")
    };
    assert_eq!(rows[0].data["price"], 31.5);
    assert_eq!(rows[0].status["price"], FieldStatus::Recovered);
    assert_eq!(before, fs::read(&baseline)?);
    fs::remove_dir_all(dir)?;
    Ok(())
}

#[test]
fn invalid_rules() {
    use blood_spider::Rule;
    let spider = Spider::new("/missing/spider");
    assert_eq!(
        spider
            .extract_many(&[""; 1001], Rule::Memory("m"))
            .unwrap_err()
            .kind(),
        ErrorKind::InvalidInput
    );
    for rule in [
        Rule::Schema(""),
        Rule::Baseline("x\0"),
        Rule::Recover("x", 74),
        Rule::Recover("x", 101),
        Rule::Memory(""),
        Rule::Memory("x\0"),
        Rule::RecoverMemory("x", 74),
        Rule::RecoverMemory("x", 101),
    ] {
        assert!(
            matches!(spider.extract_session(rule), Err(e) if e.kind() == ErrorKind::InvalidInput)
        );
        assert_eq!(
            spider.extract_lines(&[], rule).unwrap_err().kind(),
            ErrorKind::InvalidInput
        );
        assert_eq!(
            spider.extract("", rule).unwrap_err().kind(),
            ErrorKind::InvalidInput
        );
    }
}

#[test]
fn approved_layouts() -> Result<()> {
    use blood_spider::{ExtractError, Extraction, FieldStatus, Rule};
    use std::{fs, path::Path, process::Command};
    let spider = Spider::default();
    let examples = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../examples/memory");
    let changed = fs::read_to_string(examples.join("changed.html"))?;
    let dir = env::temp_dir().join(format!("spider memory {}", std::process::id()));
    fs::create_dir(&dir)?;
    let memory = dir.join("approved layouts.json");
    for name in ["first", "second"] {
        assert!(Command::new(&spider.binary)
            .arg("record")
            .arg(examples.join(format!("{name}.html")))
            .arg("--schema")
            .arg(examples.join(format!("{name}.json")))
            .arg("--output")
            .arg(dir.join(format!("{name}.json")))
            .status()?
            .success());
    }
    assert!(Command::new(&spider.binary)
        .arg("learn")
        .arg(dir.join("first.json"))
        .arg(dir.join("second.json"))
        .args(["--approve", "--output"])
        .arg(&memory)
        .status()?
        .success());
    let before = fs::read(&memory)?;
    let strict = spider.extract(&changed, Rule::Memory(&memory))?;
    let mut session = spider.extract_session(Rule::Memory(&memory))?;
    assert_eq!(session.extract(&changed)?, strict);
    session.close()?;
    assert_eq!(
        spider.extract(&changed, Rule::RecoverMemory(&memory, 89))?,
        strict
    );
    let Extraction::Review(rows) = strict else {
        panic!("{strict:?}")
    };
    assert!(rows[0].data["price"].is_null());
    assert_eq!(
        rows[0].status["price"],
        FieldStatus::Review("candidate".into())
    );
    assert_eq!(rows[1].data["price"], 19);
    let unknown = changed.replace("\"A\"", "\"C\"");
    let pages = spider.extract_many(&["", &changed, &unknown], Rule::RecoverMemory(&memory, 88))?;
    let mut session = spider.extract_session(Rule::RecoverMemory(&memory, 88))?;
    assert_eq!(session.extract_many(&["", &changed, &unknown])?, pages);
    let lines = spider.extract_lines(&[&changed], Rule::RecoverMemory(&memory, 88))?;
    assert!(lines[0].contains(r#""price":"recovered""#));
    assert_eq!(session.extract_lines(&[&changed])?, lines);
    session.close()?;
    assert_eq!(pages[0], Extraction::Error(ExtractError::NoRows));
    assert_eq!(pages[2], Extraction::Error(ExtractError::InvalidKey));
    let Extraction::Ok(rows) = &pages[1] else {
        panic!("{pages:?}")
    };
    assert_eq!(rows[0].data["price"], 14);
    assert_eq!(rows[0].status["price"], FieldStatus::Recovered);
    assert_eq!(rows[1].data["price"], 19);
    assert_eq!(rows[1].status["price"], FieldStatus::Ok);
    assert_eq!(before, fs::read(&memory)?);
    fs::remove_dir_all(dir)?;
    Ok(())
}

const PROSE_HTML: &str = "<nav>Home</nav><main><article><p>The ferry leaves the <strong>east pier</strong> every half hour.</p></article></main>";
const PLAIN: &str = "The ferry leaves the east pier every half hour.";
const FORMATTED: &str = "The ferry leaves the **east pier** every half hour.\n";

#[test]
fn prose_formats_and_sessions() -> Result<()> {
    use blood_spider::ProseSession;
    let spider = Spider::default();
    let deep = "<div>".repeat(1025);
    let pages = ["<nav>Menu</nav>", &deep, PROSE_HTML];
    assert_eq!(spider.prose(PROSE_HTML)?, PLAIN);
    assert_eq!(spider.prose_markdown(PROSE_HTML)?, FORMATTED);
    for (markdown, value) in [(false, PLAIN), (true, FORMATTED)] {
        let expected = vec![
            Page::Empty(String::new()),
            Page::Error("limit".into()),
            Page::Ok(value.into()),
        ];
        let mut session: ProseSession = if markdown {
            assert_eq!(spider.prose_markdown_many(&pages)?, expected);
            spider.prose_markdown_session()?
        } else {
            assert_eq!(spider.prose_many(&pages)?, expected);
            spider.prose_session()?
        };
        assert_eq!(session.prose("")?, "");
        assert_eq!(
            session.prose(&deep).unwrap_err().kind(),
            ErrorKind::InvalidData
        );
        assert_eq!(session.prose_many(&pages)?, expected);
        assert_eq!(session.prose(PROSE_HTML)?, value);
        session.close()?;
    }
    Ok(())
}

#[test]
fn large_file_readers_retain_the_encoded_limit() -> Result<()> {
    use blood_spider::LargeFile;
    let spider = Spider::default();
    let html = format!("{PROSE_HTML}{}", " ".repeat(2 * 1024 * 1024));
    let large: LargeFile<'_> = spider.large_file();
    assert_eq!(spider.prose_many(&[&html])?, [Page::Error("limit".into())]);
    assert_eq!(large.prose(&html)?, PLAIN);
    assert_eq!(large.prose_markdown(&html)?, FORMATTED);
    assert_eq!(large.article(&html)?.text, PLAIN);
    assert_eq!(large.collection_filtered(&html)?.text, PLAIN);
    assert_eq!(large.markdown_main(&html)?, FORMATTED);
    let oversized = "\n".repeat(2 * 1024 * 1024);
    assert_eq!(
        large.article(&oversized).unwrap_err().kind(),
        ErrorKind::InvalidInput
    );
    let mut session = large.prose_markdown_session()?;
    assert_eq!(
        session.prose(&oversized).unwrap_err().kind(),
        ErrorKind::InvalidInput
    );
    assert_eq!(session.prose(&html)?, FORMATTED);
    session.close()?;
    let mut session = large.markdown_main_session()?;
    assert_eq!(session.markdown(&html)?, FORMATTED);
    session.close()
}
