use blood_spider::{JsonLdPage, JsonLdSession, Spider};
use std::{
    env,
    io::{ErrorKind, Result},
};

#[test]
fn native_jsonld() -> Result<()> {
    let spider = Spider::default();
    let html =
        r#"<script type="application/ld+json">{"offers":{"@type":"Offer","price":9.25}}</script>"#;
    let partial = format!(r#"<script type="application/ld+json">bad</script>{html}"#);
    let filter = Some("Offer");
    assert_eq!(spider.jsonld(html, None)?.items[0].pointer, "");
    let pages = spider.jsonld_many(&[html, &partial, "", &"x".repeat(2097153), html], filter)?;
    assert!(matches!(pages[0], JsonLdPage::Ok(_)));
    assert_eq!(pages[0], pages[4]);
    let review = spider.jsonld(&partial, filter)?;
    assert_eq!(review.items[0].pointer, "/offers");
    assert_eq!(review.issues[0].reason, "invalid_json");
    assert_eq!(pages[1], JsonLdPage::Review(review));
    assert!(matches!(&pages[2], JsonLdPage::Review(r) if r.scripts == 0));
    assert_eq!(pages[3], JsonLdPage::Error("limit".into()));
    let exact = html.replace("9.25", "1.23456789012345678900");
    let lines = spider.jsonld_lines(&[&exact], filter)?;
    assert!(lines[0].contains(r#""price":1.23456789012345678900"#));
    Ok(())
}

#[test]
fn jsonld_options() {
    for name in ["", " Offer", "X ", "--type", "a\0", &"é".repeat(4097)] {
        let err = Spider::new("missing")
            .jsonld_many(&[], Some(name))
            .unwrap_err();
        assert_eq!(err.kind(), ErrorKind::InvalidInput);
        let err = Spider::new("missing")
            .jsonld_session(Some(name))
            .unwrap_err();
        assert_eq!(err.kind(), ErrorKind::InvalidInput);
    }
}

#[test]
fn jsonld_protocol() -> Result<()> {
    let Some(binary) = env::var_os("SPIDER_JSONLD_BIN") else {
        return Ok(());
    };
    let spider = Spider::new(binary);
    assert!(spider.jsonld("root", None)?.items[0].pointer.is_empty());
    assert!(spider.jsonld_many(&[], None)?.is_empty());
    let pages = spider.jsonld_many(
        &["good", "partial", "limit", "empty", "good"],
        Some("Offer"),
    )?;
    assert_eq!(pages[0], pages[4]);
    assert!(matches!(pages[0], JsonLdPage::Ok(_)));
    let JsonLdPage::Review(report) = &pages[1] else {
        panic!("expected a partial report");
    };
    assert_eq!(report.scripts, 2);
    assert_eq!(report.items[0].script, 2);
    assert_eq!(report.items[0].pointer, "/a~1b/~0");
    assert_eq!(report.items[0].value["sku"], "東京");
    assert_eq!(report.issues[0].script, 1);
    assert_eq!(report.issues[0].reason, "invalid_json");
    assert_eq!(pages[2], JsonLdPage::Error("limit".into()));
    assert!(matches!(&pages[3], JsonLdPage::Review(r) if r.scripts == 0));
    assert_eq!(
        spider.jsonld("limit", None).unwrap_err().kind(),
        ErrorKind::InvalidData
    );
    let lines = spider.jsonld_lines(
        &["exact", "partial", "limit", "empty", "good"],
        Some("Offer"),
    )?;
    assert_eq!(lines.len(), 5);
    assert_eq!(
        lines[0],
        concat!(
            r#"{"ok":true,"jsonld":{"scripts":1,"items":[{"script":1,"pointer":"","#,
            r#""value":{"@type":"Offer","sku":123456789012345678901234567890,"#,
            r#""price":1.23456789012345678900,"quoted":"1.23456789012345678900","#,
            r#""nested":[1e400,1e-400,-0,{"$serde_json::private::RawValue":"false"}]}}],"issues":[]}}"#
        )
    );
    assert!(lines[1].contains("invalid_json"));
    assert!(lines[2].contains("limit"));
    assert!(lines[3].contains(r#""scripts": 0"#));
    assert!(lines[4].contains(r#""ok": true"#));
    assert!(spider.jsonld_lines(&[], None)?.is_empty());
    for case in [
        "count",
        "pointer",
        "script",
        "duplicate",
        "value",
        "conflict",
        "reason",
        "oversize",
        "extra",
        "status",
        "wrong-exit",
        "missing",
    ] {
        assert_eq!(
            spider.jsonld_lines(&[case], None).unwrap_err().kind(),
            ErrorKind::InvalidData,
            "{case}"
        );
        assert_eq!(
            spider.jsonld_many(&[case], None).unwrap_err().kind(),
            ErrorKind::InvalidData,
            "{case}"
        );
    }
    Ok(())
}

#[test]
fn native_jsonld_session() -> Result<()> {
    let html = r#"<script type="application/ld+json">{"story":{"@type":"NewsArticle","score":9.2500}}</script>"#;
    let partial = format!(r#"<script type="application/ld+json">bad</script>{html}"#);
    let mut session: JsonLdSession = Spider::default().jsonld_session(Some("NewsArticle"))?;
    assert!(session.jsonld_many(&[])?.is_empty());
    let err = session.jsonld_lines(&[html; 1001]).unwrap_err();
    assert_eq!(err.kind(), ErrorKind::InvalidInput);
    let pages = session.jsonld_many(&[&partial, "", &"x".repeat(2097153), html])?;
    let report = session.jsonld(&partial)?;
    assert_eq!(report.issues[0].reason, "invalid_json");
    assert_eq!(pages[0], JsonLdPage::Review(report));
    assert!(matches!(&pages[1], JsonLdPage::Review(r) if r.scripts == 0));
    assert_eq!(pages[2], JsonLdPage::Error("limit".into()));
    assert!(matches!(pages[3], JsonLdPage::Ok(_)));
    assert!(session.jsonld_lines(&[html])?[0].contains(r#""score":9.2500"#));
    assert_eq!(session.jsonld(html)?.items[0].pointer, "/story");
    session.close()?;
    let mut roots = Spider::default().jsonld_session(None)?;
    assert_eq!(roots.jsonld(html)?.items[0].pointer, "");
    roots.close()
}

#[test]
fn jsonld_session_protocol() -> Result<()> {
    let Some(binary) = env::var_os("SPIDER_JSONLD_BIN") else {
        return Ok(());
    };
    let spider = Spider::new(binary);
    let mut session = spider.jsonld_session(None)?;
    let lines = session.jsonld_lines(&["exact", "limit"])?;
    assert!(lines[0].contains("1e400,1e-400,-0"));
    assert!(lines[1].contains("limit"));
    assert_eq!(session.jsonld("after-failure")?.scripts, 1);
    session.close()?;

    let mut rejected = spider.jsonld_session(None)?;
    let err = rejected.jsonld("limit").unwrap_err();
    assert_eq!(err.kind(), ErrorKind::InvalidData);
    assert_eq!(blood_spider::page_error(&err), Some("limit"));
    assert_eq!(rejected.jsonld("after-failure")?.scripts, 1);
    rejected.close()?;

    for exact in [true, false] {
        let mut broken = spider.jsonld_session(None)?;
        let pages = ["root", "pointer"];
        let err = if exact {
            broken.jsonld_lines(&pages).unwrap_err()
        } else {
            broken.jsonld_many(&pages).unwrap_err()
        };
        assert_eq!(err.kind(), ErrorKind::InvalidData);
        assert_eq!(blood_spider::page_error(&err), None);
        assert!(err.to_string().contains("page 2"));
        let err = broken.jsonld("root").unwrap_err();
        assert_eq!(err.kind(), ErrorKind::BrokenPipe);
    }
    let mut wrong = spider.jsonld_session(None)?;
    wrong.jsonld_lines(&["wrong-exit"])?;
    assert_eq!(wrong.close().unwrap_err().kind(), ErrorKind::InvalidData);
    Ok(())
}
