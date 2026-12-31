use blood_spider::{CrawlOptions, CrawlPage, CrawlSchedule, Spider};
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
