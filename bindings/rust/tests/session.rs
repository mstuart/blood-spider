use blood_spider::{ArchivePage, Extraction, Page, Rule, Spider};
use std::{
    io::{ErrorKind, Result},
    path::{Path, PathBuf},
    time::Duration,
};

fn example(name: &str) -> PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("../../examples")
        .join(name)
}

#[test]
fn markdown_sessions_keep_mode_across_empty_and_rejected_pages() -> Result<()> {
    let spider = Spider::default();
    let nav = "<nav>Menu</nav>";
    let html = "<nav>Menu</nav><main><h2>Café</h2></main>";
    let deep = "<div>".repeat(1025);
    let mut session = spider.markdown_main_session()?;
    assert!(session.markdown_many(&[])?.is_empty());
    assert_eq!(
        session.markdown_many(&[html; 1001]).unwrap_err().kind(),
        ErrorKind::InvalidInput
    );
    assert_eq!(session.markdown(nav)?, "");
    assert_eq!(
        session.markdown(&deep).unwrap_err().kind(),
        ErrorKind::InvalidData
    );
    assert_eq!(
        session.markdown_many(&[nav, &deep, html])?,
        [
            Page::Empty(String::new()),
            Page::Error("limit".into()),
            Page::Ok("## Café\n".into()),
        ]
    );
    assert_eq!(session.markdown(html)?, "## Café\n");
    session.close()?;
    let mut full = spider.markdown_session()?;
    assert_eq!(full.markdown(html)?, "Menu\n\n## Café\n");
    full.close()
}

#[test]
fn markdown_focus_keeps_the_table_and_omits_recommendations_across_calls() -> Result<()> {
    let spider = Spider::default();
    let html = std::fs::read_to_string(example("harbor-guide.html"))?;
    let focused = spider.markdown_focus(&html)?;
    assert!(focused.contains("| Botanical garden | North Pier |"));
    assert!(!focused.contains("More trips"));
    assert!(spider.markdown_main(&html)?.contains("More trips"));

    let deep = "<div>".repeat(1025);
    let pages = ["", &deep, &html];
    let expected = [
        Page::Empty(String::new()),
        Page::Error("limit".into()),
        Page::Ok(focused.clone()),
    ];
    assert_eq!(spider.markdown_focus_many(&pages)?, expected);
    let mut session = spider.markdown_focus_session()?;
    assert_eq!(session.markdown_many(&pages)?, expected);
    assert_eq!(session.markdown(&html)?, focused);
    session.close()?;

    let padded = format!("{html}{}", " ".repeat(2 * 1024 * 1024));
    let mut large = spider.large_file().markdown_focus_session()?;
    assert_eq!(large.markdown(&padded)?, focused);
    large.close()
}

#[test]
fn archive_session_resolves_each_page_against_its_own_url() -> Result<()> {
    let spider = Spider::default();
    let html = r#"<a href="next#top">東京</a><a href="https://a.test/more">More</a>"#;
    let pages =
        ["https://a.test/docs/", "offline", "https://b.test/"].map(|url| ArchivePage { url, html });
    let expected = spider.archive_links(&pages)?;
    let mut session = spider.archive_session()?;
    assert!(session.archive_links(&[])?.is_empty());
    assert_eq!(Page::Ok(session.links(html, pages[0].url)?), expected[0]);
    assert_eq!(
        session.archive_links(&[pages[0]; 1001]).unwrap_err().kind(),
        ErrorKind::InvalidInput
    );
    let rejected = session.links(html, "offline").unwrap_err();
    assert_eq!(rejected.kind(), ErrorKind::InvalidData);
    assert_eq!(blood_spider::page_error(&rejected), Some("invalid_url"));
    assert_eq!(session.archive_links(&pages)?, expected);
    assert_eq!(
        session.links(html, "https://b.test/")?,
        ["https://b.test/next"]
    );
    session.close()?;
    spider.archive_session()?.close()
}

#[test]
fn extraction_lines_keep_prices_reviews_and_page_errors() -> Result<()> {
    let spider = Spider::default();
    let schema = example("product.json");
    let rule = Rule::Schema(&schema);
    let original = std::fs::read_to_string(example("original.html"))?;
    let prices = [
        "29.00",
        "123456789012345.68",
        "123456789012345.69",
        "9007199254740993",
    ];
    let html = prices.map(|price| original.replace("29.00", price));
    let invalid = original.replace("29.00", "invalid");
    let mut pages = html.each_ref().map(String::as_str).to_vec();
    pages.extend([invalid.as_str(), ""]);
    let lines = spider.extract_lines(&pages, rule)?;
    assert!(lines.iter().all(|line| !line.contains('\n')));
    for (line, price) in lines.iter().zip(prices) {
        assert!(line.contains(&format!(r#""price":{price}"#)));
    }
    assert!(lines[4].contains(r#""price":null"#));
    assert!(lines[4].contains(r#""price":"invalid""#));
    assert_eq!(lines[5], r#"{"ok":false,"error":"no_rows"}"#);
    assert!(spider.extract_lines(&[], rule)?.is_empty());

    let mut session = spider.extract_session(rule)?;
    assert_eq!(
        session.extract_lines(&[""; 1001]).unwrap_err().kind(),
        ErrorKind::InvalidInput
    );
    assert_eq!(session.extract_lines(&pages)?, lines);
    assert!(session.extract_lines(&[])?.is_empty());
    assert!(matches!(session.extract(&original)?, Extraction::Ok(_)));
    session.close()
}

#[test]
fn invalid_input_does_not_send_partial_requests() -> Result<()> {
    let schema = example("product.json");
    let rule = Rule::Schema(&schema);
    let mut spider = Spider::default();
    let mut session = spider.extract_session(rule)?;
    for pages in [
        vec![""; 1001],
        vec!["first", &"\n".repeat(2 * 1024 * 1024)],
        vec![&"x".repeat(2 * 1024 * 1024); 8],
    ] {
        assert_eq!(
            session.extract_many(&pages).unwrap_err().kind(),
            ErrorKind::InvalidInput
        );
    }
    let page = std::fs::read_to_string(example("original.html"))?;
    assert!(matches!(session.extract(&page)?, Extraction::Ok(_)));
    session.close()?;
    spider.extract_session(rule)?.close()?;
    spider.timeout = Duration::ZERO;
    assert!(matches!(spider.extract_session(rule), Err(e) if e.kind() == ErrorKind::InvalidInput));
    Ok(())
}

#[test]
fn exchanges_larger_than_pipe_buffers_progress_in_both_directions() -> Result<()> {
    let schema = example("product.json");
    let text = std::fs::read_to_string(example("original.html"))?
        .replace("Field Notes", &"X".repeat(9000));
    let spider = Spider::default();
    let expected = spider.extract(&text, Rule::Schema(&schema))?;
    assert!(
        matches!(&expected, Extraction::Ok(rows) if rows[0].data["title"].as_str().unwrap().len() >= 9000)
    );
    let mut session = spider.extract_session(Rule::Schema(schema))?;
    for _ in 0..2 {
        let batch = vec![text.as_str(); 48];
        assert_eq!(session.extract_many(&batch)?, vec![expected.clone(); 48]);
    }
    session.close()
}

#[cfg(unix)]
mod stubs {
    use super::*;

    fn stub() -> Spider {
        let mut spider =
            Spider::new(Path::new(env!("CARGO_MANIFEST_DIR")).join("tests/session_worker.sh"));
        spider.timeout = Duration::from_secs(10);
        spider
    }

    #[test]
    fn one_process_checks_cumulative_status_on_close() -> Result<()> {
        for status in [0, 1, 2] {
            let mut session =
                stub().extract_session(Rule::Schema(format!("cumulative {status}")))?;
            assert!(matches!(session.extract("one")?, Extraction::Ok(_)));
            assert!(matches!(session.extract("two")?, Extraction::Error(_)));
            assert!(matches!(session.extract("three")?, Extraction::Ok(_)));
            match status {
                0 => assert_eq!(session.close().unwrap_err().kind(), ErrorKind::InvalidData),
                1 => session.close()?,
                _ => assert_eq!(session.close().unwrap_err().kind(), ErrorKind::Other),
            }
        }
        Ok(())
    }

    #[test]
    fn extraction_lines_check_framing_recovery_and_exit() -> Result<()> {
        let spider = stub();
        let rule = Rule::Schema("cumulative 0");
        let pages = ["one", "two", "three"];
        assert_eq!(
            spider.extract_lines(&pages, rule).unwrap_err().kind(),
            ErrorKind::InvalidData
        );
        let mut session = spider.extract_session(rule)?;
        session.extract_lines(&pages)?;
        assert_eq!(session.close().unwrap_err().kind(), ErrorKind::InvalidData);

        for mode in ["no-newline", "recovered", "encoding"] {
            let mut broken = spider.extract_session(Rule::Schema(mode))?;
            assert_eq!(
                broken.extract_lines(&["test"]).unwrap_err().kind(),
                ErrorKind::InvalidData
            );
            assert_eq!(
                broken.extract("again").unwrap_err().kind(),
                ErrorKind::BrokenPipe
            );
        }
        Ok(())
    }

    #[test]
    fn broken_frames_and_limits_poison_the_session() -> Result<()> {
        for mode in [
            "no-newline",
            "extra",
            "bad-json",
            "encoding",
            "recovered",
            "stderr",
            "stdout",
        ] {
            let mut session = stub().extract_session(Rule::Schema(mode))?;
            assert_eq!(
                session.extract("test").unwrap_err().kind(),
                ErrorKind::InvalidData,
                "{mode}"
            );
            assert_eq!(
                session.extract("again").unwrap_err().kind(),
                ErrorKind::BrokenPipe
            );
            assert!(session.close().is_err());
        }
        Ok(())
    }

    #[test]
    fn checks_trailing_output_and_exit_even_without_requests() -> Result<()> {
        for mode in ["extra-on-close", "wrong-on-close"] {
            let session = stub().extract_session(Rule::Schema(mode))?;
            assert_eq!(session.close().unwrap_err().kind(), ErrorKind::InvalidData);
        }
        let mut session = stub().extract_session(Rule::Schema("startup"))?;
        assert!(session
            .extract("")
            .unwrap_err()
            .to_string()
            .contains("invalid schema"));
        Ok(())
    }

    #[test]
    fn timeouts_cover_blocked_writes_and_shutdown() -> Result<()> {
        let mut spider = stub();
        spider.timeout = Duration::from_millis(100);
        let mut session = spider.extract_session(Rule::Schema("slow"))?;
        assert_eq!(
            session.extract(&"x".repeat(256 * 1024)).unwrap_err().kind(),
            ErrorKind::TimedOut
        );
        assert_eq!(
            session.extract("").unwrap_err().kind(),
            ErrorKind::BrokenPipe
        );
        let session = spider.extract_session(Rule::Schema("slow"))?;
        assert_eq!(session.close().unwrap_err().kind(), ErrorKind::TimedOut);
        Ok(())
    }

    #[cfg(target_os = "linux")]
    #[test]
    fn dropping_a_session_reaps_its_child() -> Result<()> {
        let mut session = stub().extract_session(Rule::Schema("pid"))?;
        let Extraction::Ok(rows) = session.extract("test")? else {
            panic!()
        };
        let path = Path::new("/proc").join(&rows[0].key);
        assert!(path.exists());
        drop(session);
        assert!(!path.exists());
        Ok(())
    }
}
