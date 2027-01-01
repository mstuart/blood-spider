use blood_spider::{
    CollectionRegion, CrawlArticle, CrawlCollection, CrawlOptions, CrawlPage, CrawlSchedule, Spider,
};
use std::{
    io::{BufRead, BufReader, ErrorKind, Read, Result, Write},
    net::{TcpListener, TcpStream},
    sync::mpsc,
    thread,
    time::Duration,
};

const INDEX: &str = r#"<a class="product" href="/item#top">Item</a>
<a class="product" href="/item">Duplicate</a>
<a class="product" href="/blocked">Robots</a>
<a class="product" rel="nofollow" href="/private">Private</a>
<a href="/other">Unrelated</a>"#;
const ITEM: &str = "<h1>Café</h1>\n";

fn request(listener: &TcpListener, path: &str) -> Result<TcpStream> {
    let (stream, _) = listener.accept()?;
    stream.set_read_timeout(Some(Duration::from_secs(5)))?;
    let mut lines = BufReader::new(&stream).lines();
    let request = lines.next().unwrap()?;
    assert_eq!(request.split_whitespace().nth(1), Some(path));
    for line in lines {
        if line?.is_empty() {
            break;
        }
    }
    Ok(stream)
}

fn reply(mut stream: TcpStream, code: u16, body: &str) -> Result<()> {
    write!(stream, "HTTP/1.1 {code} Response\r\nContent-Type: text/html; charset=utf-8\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}", body.len())
}

#[test]
fn robots_denial_preserves_the_cli_error() -> Result<()> {
    let listener = TcpListener::bind("127.0.0.1:0")?;
    let url = format!("http://{}/blocked", listener.local_addr()?);
    let server = thread::spawn(move || {
        reply(
            request(&listener, "/robots.txt")?,
            200,
            "User-agent: *\nDisallow: /blocked\n",
        )
    });
    let mut pages = Spider::default().crawl_pages(&url, CrawlOptions::default())?;
    assert!(pages
        .next()
        .unwrap()
        .unwrap_err()
        .to_string()
        .contains("Robots"));
    server.join().unwrap()
}

#[test]
fn cancelling_a_pending_request_closes_the_connection() -> Result<()> {
    let listener = TcpListener::bind("127.0.0.1:0")?;
    let url = format!("http://{}/", listener.local_addr()?);
    let (pending, ready) = mpsc::channel();
    let server = thread::spawn(move || -> Result<()> {
        reply(
            request(&listener, "/robots.txt")?,
            200,
            "User-agent: *\nAllow: /\n",
        )?;
        reply(request(&listener, "/")?, 200, "<a href='/item'>Item</a>")?;
        let mut stream = request(&listener, "/item")?;
        pending.send(()).unwrap();
        match stream.read(&mut [0]) {
            Ok(0) => Ok(()),
            Err(error) if error.kind() == ErrorKind::ConnectionReset => Ok(()),
            result => panic!("expected a closed stream, got {result:?}"),
        }
    });
    let mut pages = Spider::default().crawl_pages(&url, CrawlOptions::default())?;
    assert_eq!(pages.next().unwrap()?.depth, 0);
    ready.recv_timeout(Duration::from_secs(5)).unwrap();
    pages.close();
    assert!(pages.next().is_none());
    server.join().unwrap()
}

#[test]
fn seed_arrives_before_the_product_and_late_failures_are_reported() -> Result<()> {
    for status in [200, 501] {
        let listener = TcpListener::bind("127.0.0.1:0")?;
        let url = format!("http://{}/", listener.local_addr()?);
        let (release, gate) = mpsc::channel();
        let server = thread::spawn(move || -> Result<()> {
            for (path, code, body) in [
                ("/robots.txt", 200, "User-agent: *\nDisallow: /blocked\n"),
                ("/", 200, INDEX),
                ("/item", status, ITEM),
            ] {
                let stream = request(&listener, path)?;
                if path == "/item" {
                    gate.recv_timeout(Duration::from_secs(10)).unwrap();
                }
                reply(stream, code, body)?;
            }
            Ok(())
        });
        let mut spider = Spider::default();
        spider.timeout = Duration::from_secs(5);
        let mut pages = spider.crawl_pages(
            &url,
            CrawlOptions {
                follow: Some("a.product"),
                depth: 1,
                limit: 25,
            },
        )?;
        assert_eq!(
            pages.next().unwrap()?,
            CrawlPage {
                url: url.clone(),
                html: INDEX.into(),
                status: 200,
                depth: 0,
            }
        );
        release.send(()).unwrap();
        if status == 200 {
            assert_eq!(
                pages.next().unwrap()?,
                CrawlPage {
                    url: format!("{url}item"),
                    html: ITEM.into(),
                    status,
                    depth: 1,
                }
            );
        } else {
            let error = pages.next().unwrap().unwrap_err().to_string();
            assert!(
                error.contains("exited with 2") && error.contains("501"),
                "{error}"
            );
        }
        assert!(pages.next().is_none());
        assert!(pages.next().is_none());
        server.join().unwrap()?;
    }
    Ok(())
}

// Navigation-only pages have links but neither reader should emit a body.
fn reader_site(item: Option<&'static str>) -> Result<(String, thread::JoinHandle<Result<()>>)> {
    let listener = TcpListener::bind("127.0.0.1:0")?;
    let url = format!("http://{}/", listener.local_addr()?);
    let server = thread::spawn(move || {
        reply(
            request(&listener, "/robots.txt")?,
            200,
            "User-agent: *\nAllow: /\n",
        )?;
        reply(
            request(&listener, "/")?,
            200,
            "<nav><a class='entry' href='/item'>Item</a></nav>",
        )?;
        if let Some(html) = item {
            reply(request(&listener, "/item")?, 200, html)?;
        }
        Ok(())
    });
    Ok((url, server))
}

#[test]
fn readers_follow_links_on_a_skipped_seed() -> Result<()> {
    let spider = Spider::default();
    let options = CrawlOptions {
        follow: Some("a.entry"),
        depth: 1,
        limit: 2,
    };
    let schedule = CrawlSchedule {
        delay_ms: 0,
        retries: 0,
        ..Default::default()
    };
    let (url, server) = reader_site(Some(
        r#"<head><meta name="author" content="Ada Lane">
        <link rel="canonical" href="https://example.org/harbor/ferry"></head>
        <article><h1>Evening crossing</h1>
        <p>The ferry will leave West Pier at 21:30 on Fridays from July.</p>
        <p>Tickets for the new crossing go on sale on Monday.</p></article>"#,
    ))?;
    let articles = spider
        .with_request_timeout_ms(5000)
        .crawl_articles_with_schedule(&url, options, schedule)?
        .collect::<Result<Vec<CrawlArticle>>>()?;
    server.join().unwrap()?;
    assert_eq!(articles.len(), 1);
    assert_eq!(articles[0].source, format!("{url}item"));
    assert_eq!(articles[0].article.author, "Ada Lane");
    assert_eq!(
        articles[0].article.canonical,
        "https://example.org/harbor/ferry"
    );
    assert_eq!(articles[0].article.blocks, 2);

    let (url, server) = reader_site(Some(
        "<main><div class='filter-options'>Sizes</div><ul><li>North</li><li>South</li></ul></main>",
    ))?;
    let collections = spider
        .crawl_collections_with_schedule(&url, options, schedule, true)?
        .collect::<Result<Vec<CrawlCollection>>>()?;
    server.join().unwrap()?;
    assert_eq!(collections.len(), 1);
    assert_eq!(collections[0].source, format!("{url}item"));
    assert_eq!(collections[0].collection.region, CollectionRegion::Main);
    assert_eq!(collections[0].collection.blocks, 2);
    assert_eq!(collections[0].collection.text, "North\n\nSouth");
    Ok(())
}

#[test]
fn a_crawl_without_reader_text_reports_exit_one() -> Result<()> {
    let spider = Spider::default();
    let options = CrawlOptions {
        depth: 0,
        ..Default::default()
    };
    let (url, server) = reader_site(None)?;
    let mut articles = spider.crawl_articles(&url, options)?;
    let error = articles.next().unwrap().unwrap_err();
    assert!(error.to_string().contains("exited with 1"), "{error}");
    assert!(articles.next().is_none());
    server.join().unwrap()?;

    let (url, server) = reader_site(None)?;
    let mut collections = spider.crawl_collections(&url, options, false)?;
    let error = collections.next().unwrap().unwrap_err();
    assert!(error.to_string().contains("exited with 1"), "{error}");
    assert!(collections.next().is_none());
    server.join().unwrap()
}

#[test]
fn reject_invalid_options_before_spawn() {
    let mut spider = Spider::new("no-such-spider");
    let defaults = CrawlOptions::default();
    for url in [
        "--renderer",
        "file:///a",
        "https://",
        "https://u:p@host/",
        "http://127.1:8000/",
        "http://%31%32%37.%31/",
        "http://127.0.0.01/",
        "http://0x7f000001/",
        "http://2130706433/",
        "http://host:0/",
        "http://host:65536/",
        "http://host:/",
        "http://host/ ",
        "https://host/\\",
        "http://[::1]extra/",
        "http://host/\0",
        &format!("https://host/{}", "x".repeat(8192)),
    ] {
        assert_eq!(
            spider.crawl_pages(url, defaults).unwrap_err().kind(),
            ErrorKind::InvalidInput
        );
    }
    let url = "https://example.test/";
    for options in [
        CrawlOptions {
            depth: 33,
            ..defaults
        },
        CrawlOptions {
            limit: 0,
            ..defaults
        },
        CrawlOptions {
            limit: 1001,
            ..defaults
        },
    ] {
        assert_eq!(
            spider.crawl_pages(url, options).unwrap_err().kind(),
            ErrorKind::InvalidInput
        );
    }
    for follow in ["", "  ", " --renderer", "a\0", &"é".repeat(257)] {
        let options = CrawlOptions {
            follow: Some(follow),
            ..defaults
        };
        assert_eq!(
            spider.crawl_pages(url, options).unwrap_err().kind(),
            ErrorKind::InvalidInput
        );
    }
    spider.timeout = Duration::ZERO;
    assert_eq!(
        spider.crawl_pages(url, defaults).unwrap_err().kind(),
        ErrorKind::InvalidInput
    );
}

#[test]
fn reject_invalid_schedules_before_spawn() {
    let spider = Spider::new("no-such-spider");
    let options = CrawlOptions::default();
    let http = "http://example.test/";
    let https = "https://example.test/";
    let defaults = CrawlSchedule::default();
    let fixed = CrawlSchedule {
        window: Some(16),
        delay_ms: 0,
        retries: 0,
        ..defaults
    };
    for schedule in [
        CrawlSchedule {
            jobs: 0,
            ..defaults
        },
        CrawlSchedule {
            jobs: 17,
            ..defaults
        },
        CrawlSchedule {
            delay_ms: 60_001,
            ..defaults
        },
        CrawlSchedule {
            retries: 6,
            ..defaults
        },
        CrawlSchedule {
            window: Some(0),
            ..fixed
        },
        CrawlSchedule {
            window: Some(1),
            ..fixed
        },
        CrawlSchedule {
            window: Some(17),
            ..fixed
        },
        CrawlSchedule {
            delay_ms: 250,
            ..fixed
        },
        CrawlSchedule {
            retries: 2,
            ..fixed
        },
        CrawlSchedule {
            rolling: true,
            window: None,
            ..fixed
        },
        CrawlSchedule {
            rolling_per_worker: true,
            window: None,
            ..fixed
        },
        CrawlSchedule {
            rolling: true,
            rolling_per_worker: true,
            ..fixed
        },
    ] {
        let error = spider
            .crawl_pages_with_schedule(http, options, schedule)
            .unwrap_err();
        assert_eq!(error.kind(), ErrorKind::InvalidInput, "{schedule:?}");
    }
    let error = spider
        .crawl_pages_with_schedule(https, options, fixed)
        .unwrap_err();
    assert_eq!(error.kind(), ErrorKind::InvalidInput);
    for path in [
        "",
        "  ",
        "--renderer",
        "pool\0",
        "https://example.test/pool",
    ] {
        let client = spider.clone().with_https_pool(path);
        let error = client.crawl_pages(https, options).unwrap_err();
        assert_eq!(error.kind(), ErrorKind::InvalidInput, "{path:?}");
    }
    let pooled = spider.with_https_pool("./spider-pool");
    for schedule in [
        CrawlSchedule {
            window: Some(65),
            ..fixed
        },
        CrawlSchedule {
            rolling: true,
            window: Some(1),
            ..fixed
        },
        CrawlSchedule {
            rolling_per_worker: true,
            window: Some(64),
            ..fixed
        },
    ] {
        let error = pooled
            .crawl_pages_with_schedule(https, options, schedule)
            .unwrap_err();
        assert_eq!(error.kind(), ErrorKind::InvalidInput, "{schedule:?}");
    }
}

#[cfg(unix)]
mod stubs {
    use super::*;
    use blood_spider::CrawlStream;
    use std::path::Path;

    fn stub() -> Spider {
        Spider::new(Path::new(env!("CARGO_MANIFEST_DIR")).join("tests/crawl_worker.sh"))
    }

    #[test]
    fn native_request_timeout_is_optional_and_independent_of_stream_deadlines() -> Result<()> {
        let options = CrawlOptions::default();
        let url = "https://example.test/docs-args";
        let http = "http://example.test/schedule";
        let spider = stub();
        for ms in [0, 120_001, u32::MAX] {
            let missing = Spider::new("missing");
            let timed = missing.with_request_timeout_ms(ms);
            assert_eq!(
                timed.crawl_pages(http, options).unwrap_err().kind(),
                ErrorKind::InvalidInput
            );
            assert_eq!(
                timed.crawl_articles(url, options).unwrap_err().kind(),
                ErrorKind::InvalidInput
            );
            assert_eq!(
                timed
                    .crawl_collections(url, options, true)
                    .unwrap_err()
                    .kind(),
                ErrorKind::InvalidInput
            );
        }
        let timed = spider.with_request_timeout_ms(1);
        let pages = timed
            .crawl_pages(http, options)?
            .collect::<Result<Vec<_>>>()?;
        assert_eq!(pages[0].html, "--timeout-ms|1");
        let pages = spider
            .crawl_pages(http, options)?
            .collect::<Result<Vec<_>>>()?;
        assert_eq!(pages[0].html, "");

        let pooled = spider.with_https_pool("./pool");
        let timed = pooled.with_request_timeout_ms(120_000);
        let articles = timed
            .crawl_articles(url, options)?
            .collect::<Result<Vec<_>>>()?;
        assert_eq!(
            articles[0].article.text,
            "--https-pool|./pool|--timeout-ms|120000|--articles"
        );
        let schedule = CrawlSchedule {
            delay_ms: 0,
            retries: 0,
            window: Some(64),
            rolling: true,
            ..Default::default()
        };
        let lists = timed
            .crawl_collections_with_schedule(url, options, schedule, true)?
            .collect::<Result<Vec<_>>>()?;
        assert_eq!(
            lists[0].collection.text,
            concat!(
                "--https-pool|./pool|--timeout-ms|120000|--jobs|2|--delay-ms|0|--retries|0",
                "|--window|64|--rolling|--collections|--filter-controls"
            )
        );
        Ok(())
    }

    #[test]
    fn schedule_flags_and_https_helper_scope() -> Result<()> {
        let flags = |stream: CrawlStream| -> Result<String> {
            let mut pages = stream.collect::<Result<Vec<_>>>()?;
            assert_eq!(pages.len(), 1);
            Ok(pages.pop().unwrap().html)
        };
        let http = "http://example.test/schedule";
        let https = "https://example.test/schedule";
        let options = CrawlOptions {
            follow: Some("a.product"),
            ..Default::default()
        };
        let defaults = CrawlSchedule::default();
        assert_eq!(
            flags(stub().crawl_pages_with_schedule(https, options, defaults)?)?,
            "--follow|a.product|--jobs|2|--delay-ms|250|--retries|2"
        );
        let pooled = stub().with_https_pool("./trusted bin/spider-pool");
        let fixed = CrawlSchedule {
            jobs: 16,
            delay_ms: 0,
            retries: 0,
            window: Some(16),
            ..defaults
        };
        let prefix = "--follow|a.product";
        let args = "--jobs|16|--delay-ms|0|--retries|0|--window";
        let helper = "--https-pool|./trusted bin/spider-pool";
        assert_eq!(
            flags(pooled.crawl_pages(https, options)?)?,
            format!("{prefix}|{helper}")
        );
        for (url, schedule, expected) in [
            (http, fixed, format!("{prefix}|{args}|16")),
            (
                http,
                CrawlSchedule {
                    rolling: true,
                    ..fixed
                },
                format!("{prefix}|{args}|16|--rolling"),
            ),
            (
                http,
                CrawlSchedule {
                    rolling_per_worker: true,
                    ..fixed
                },
                format!("{prefix}|{args}|16|--rolling-per-worker"),
            ),
            (https, fixed, format!("{prefix}|{helper}|{args}|16")),
            (
                https,
                CrawlSchedule {
                    rolling: true,
                    ..fixed
                },
                format!("{prefix}|{helper}|{args}|16|--rolling"),
            ),
            (
                https,
                CrawlSchedule {
                    rolling: true,
                    window: Some(17),
                    ..fixed
                },
                format!("{prefix}|{helper}|{args}|17|--rolling"),
            ),
            (
                https,
                CrawlSchedule {
                    window: Some(64),
                    ..fixed
                },
                format!("{prefix}|{helper}|{args}|64"),
            ),
        ] {
            assert_eq!(
                flags(pooled.crawl_pages_with_schedule(url, options, schedule)?)?,
                expected
            );
        }
        Ok(())
    }

    #[test]
    fn pooled_readers_forward_the_helper_schedule_and_filter() -> Result<()> {
        let pooled = stub().with_https_pool("./pool");
        let url = "https://example.test/docs-args";
        let options = CrawlOptions::default();
        let schedule = CrawlSchedule::default();
        let helper = "--https-pool|./pool";
        let scheduled = format!("{helper}|--jobs|2|--delay-ms|250|--retries|2");
        for (stream, expected) in [
            (pooled.crawl_articles(url, options)?, helper),
            (
                pooled.crawl_articles_with_schedule(url, options, schedule)?,
                scheduled.as_str(),
            ),
        ] {
            let records = stream.collect::<Result<Vec<_>>>()?;
            assert_eq!(records[0].article.text, format!("{expected}|--articles"));
        }
        for (stream, expected) in [
            (
                pooled.crawl_collections(url, options, false)?,
                format!("{helper}|--collections"),
            ),
            (
                pooled.crawl_collections_with_schedule(url, options, schedule, true)?,
                format!("{scheduled}|--collections|--filter-controls"),
            ),
        ] {
            let records = stream.collect::<Result<Vec<_>>>()?;
            assert_eq!(records[0].collection.text, expected);
        }
        Ok(())
    }

    #[test]
    fn reject_invalid_reader_frames() -> Result<()> {
        let options = CrawlOptions::default();
        for mode in [
            "docs-other",
            "docs-fragment",
            "docs-duplicate-field",
            "docs-extra",
            "docs-missing",
            "docs-empty",
            "docs-count",
            "docs-bad-type",
            "depth",
            "empty",
        ] {
            let url = format!("https://example.test/{mode}");
            let mut articles = stub().crawl_articles(&url, options)?;
            let mut collections = stub().crawl_collections(&url, options, false)?;
            for error in [
                articles.next().unwrap().unwrap_err(),
                collections.next().unwrap().unwrap_err(),
            ] {
                assert_eq!(error.kind(), ErrorKind::InvalidData, "{mode}: {error}");
            }
            assert!(articles.next().is_none());
            assert!(collections.next().is_none());
        }
        for mode in ["array", "region"] {
            let url = format!("https://example.test/docs-{mode}");
            let mut records = stub().crawl_collections(&url, options, false)?;
            assert_eq!(
                records.next().unwrap().unwrap_err().kind(),
                ErrorKind::InvalidData
            );
        }
        Ok(())
    }

    #[test]
    fn reader_errors_follow_the_valid_prefix() -> Result<()> {
        let options = CrawlOptions::default();
        for (mode, options, detail) in [
            ("duplicate", options, "invalid crawl article 2"),
            (
                "pair",
                CrawlOptions {
                    limit: 1,
                    ..options
                },
                "invalid crawl article 2",
            ),
            (
                "pair",
                CrawlOptions {
                    depth: 0,
                    ..options
                },
                "invalid crawl article 2",
            ),
            ("failed", options, "exited with 2 failed fetch"),
        ] {
            let url = format!("https://example.test/docs-{mode}");
            let mut records = stub().crawl_articles(&url, options)?;
            assert_eq!(records.next().unwrap()?.article.text, "hello");
            let error = records.next().unwrap().unwrap_err();
            assert!(error.to_string().contains(detail), "{error}");
            assert!(records.next().is_none());
        }
        Ok(())
    }

    #[cfg(target_os = "linux")]
    #[test]
    fn reader_cancellation_and_errors_reap_the_worker() -> Result<()> {
        let mut spider = stub();
        spider.timeout = Duration::from_millis(500);
        let options = CrawlOptions::default();
        for action in ["drop", "close", "timeout", "malformed"] {
            let mode = if action == "malformed" {
                "bad-pid"
            } else {
                "pid"
            };
            let url = format!("https://example.test/docs-{mode}");
            let mut records = spider.crawl_collections(&url, options, false)?;
            let path = Path::new("/proc").join(records.next().unwrap()?.collection.text);
            assert!(path.exists());
            match action {
                "drop" => drop(records),
                "close" => records.close(),
                "timeout" => assert_eq!(
                    records.next().unwrap().unwrap_err().kind(),
                    ErrorKind::TimedOut
                ),
                _ => assert_eq!(
                    records.next().unwrap().unwrap_err().kind(),
                    ErrorKind::InvalidData
                ),
            }
            assert!(!path.exists(), "{action}");
        }
        Ok(())
    }

    fn stream(mode: &str) -> Result<CrawlStream> {
        stub().crawl_pages(
            &format!("https://example.test/{mode}"),
            CrawlOptions::default(),
        )
    }

    #[test]
    fn defaults_and_bad_seed_frames() -> Result<()> {
        let pages = stream("defaults")?.collect::<Result<Vec<_>>>()?;
        assert_eq!(pages.len(), 1);
        assert_eq!(pages[0].html, "hello");
        for mode in [
            "empty",
            "malformed",
            "encoding",
            "duplicate-field",
            "array",
            "wrong-type",
            "extra",
            "depth",
            "missing",
            "other",
            "fragment",
            "partial",
            "frame",
            "stderr",
            "html",
        ] {
            let mut pages = stream(mode)?;
            let error = pages.next().unwrap().unwrap_err();
            assert_eq!(error.kind(), ErrorKind::InvalidData, "{mode}: {error}");
            assert!(pages.next().is_none());
        }
        Ok(())
    }

    #[test]
    fn errors_arrive_after_the_valid_prefix() -> Result<()> {
        for (mode, detail) in [
            ("failed", "exited with 1"),
            ("diagnostic", "exited with 2 failed fetch"),
            ("broken", "invalid crawl page 2"),
            ("unterminated", "unterminated"),
            ("duplicate", "invalid crawl page 2"),
            ("skipped", "invalid crawl page 2"),
        ] {
            let mut pages = stream(mode)?;
            assert_eq!(pages.next().unwrap()?.html, "hello");
            let error = pages.next().unwrap().unwrap_err();
            assert!(error.to_string().contains(detail), "{mode}: {error}");
            assert!(pages.next().is_none());
        }
        Ok(())
    }

    #[test]
    fn enforce_depth_and_page_limit() -> Result<()> {
        for options in [
            CrawlOptions {
                depth: 0,
                ..Default::default()
            },
            CrawlOptions {
                limit: 1,
                ..Default::default()
            },
        ] {
            let mut pages = stub().crawl_pages("https://example.test/pair", options)?;
            assert_eq!(pages.next().unwrap()?.depth, 0);
            assert_eq!(
                pages.next().unwrap().unwrap_err().kind(),
                ErrorKind::InvalidData
            );
        }
        Ok(())
    }

    #[test]
    fn timeout_covers_incomplete_output_and_final_exit_but_excludes_idle_time() -> Result<()> {
        let mut spider = stub();
        spider.timeout = Duration::from_millis(300);
        for mode in ["blocked", "exit-wait", "pid"] {
            let mut pages = spider.crawl_pages(
                &format!("https://example.test/{mode}"),
                CrawlOptions::default(),
            )?;
            if mode == "pid" {
                thread::sleep(Duration::from_millis(400));
                assert_eq!(pages.next().unwrap()?.depth, 0);
            }
            assert_eq!(
                pages.next().unwrap().unwrap_err().kind(),
                ErrorKind::TimedOut
            );
            assert!(pages.next().is_none());
        }
        Ok(())
    }

    #[cfg(target_os = "linux")]
    #[test]
    fn close_and_drop_reap_the_worker() -> Result<()> {
        for close in [true, false] {
            let mut pages = stream("pid")?;
            let path = Path::new("/proc").join(pages.next().unwrap()?.html);
            assert!(path.exists());
            if close {
                pages.close();
                pages.close();
                assert!(pages.next().is_none());
                assert!(!path.exists());
            }
            drop(pages);
            assert!(!path.exists());
        }
        Ok(())
    }

    #[test]
    fn stream_more_than_the_whole_batch_limit() -> Result<()> {
        let mut pages = stub().crawl_pages(
            "https://example.test/large",
            CrawlOptions {
                limit: 66,
                ..Default::default()
            },
        )?;
        let seed = pages.next().unwrap()?;
        assert_eq!(seed.depth, 0);
        #[cfg(target_os = "linux")]
        {
            // The worker must still be blocked writing the first large item.
            thread::sleep(Duration::from_millis(250));
            let status = std::fs::read_to_string(format!("/proc/{}/status", seed.html))?;
            assert!(!status.contains("State:\tZ"));
        }
        let total = pages.try_fold(0, |n, page| -> Result<usize> { Ok(n + page?.html.len()) })?;
        assert_eq!(total, 65 * 1024 * 1024);
        Ok(())
    }
}
