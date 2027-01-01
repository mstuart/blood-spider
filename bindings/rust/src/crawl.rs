//! Live, same-origin crawling with a single streaming CLI process.
use super::{
    invalid, session::CrawlReader, unique_fields, valid_blocks, Article, Collection, Spider,
};
use serde::{de::DeserializeOwned, Deserialize, Deserializer};
use std::{
    collections::HashSet,
    io::{self, Error, ErrorKind},
    net::{Ipv4Addr, Ipv6Addr},
    path::{Path, PathBuf},
    process::Command,
};

const PAGE_LIMIT: usize = 2 * 1024 * 1024;
const URL_LIMIT: usize = 8192;
// A JSON escape can take six bytes for a single input byte.
const FRAME_LIMIT: usize = 6 * (PAGE_LIMIT + URL_LIMIT) + 1024;

/// Link selection and bounds for page, article, and collection crawls.
#[derive(Debug, Clone, Copy)]
pub struct CrawlOptions<'a> {
    /// Follow links matching this CSS selector, or all a and area links by default.
    pub follow: Option<&'a str>,
    /// Maximum depth from the seed, from 0 to 32 (default 2).
    pub depth: u8,
    /// Page attempts including the seed, from 1 to 1000 (default 50).
    pub limit: usize,
}

impl Default for CrawlOptions<'_> {
    fn default() -> Self {
        Self {
            follow: None,
            depth: 2,
            limit: 50,
        }
    }
}

/// Request scheduling for the `*_with_schedule` crawl methods.
/// Set both `delay_ms` and `retries` to zero to use a window.
#[derive(Debug, Clone, Copy)]
pub struct CrawlSchedule {
    /// Maximum concurrent requests, from 1 to 16 (default 2).
    pub jobs: u8,
    /// Request delay in milliseconds, from 0 to 60,000 (default 250).
    pub delay_ms: u32,
    /// Retries per request, from 0 to 5 (default 2).
    pub retries: u8,
    /// From `jobs` through 16 for HTTP or 64 for HTTPS with [`Spider::with_https_pool`].
    pub window: Option<u8>,
    /// Stream in discovery order as requests finish. HTTPS requires a matching helper.
    pub rolling: bool,
    /// Give each HTTP worker its own connection. Use instead of `rolling`.
    pub rolling_per_worker: bool,
}

impl Default for CrawlSchedule {
    fn default() -> Self {
        Self {
            jobs: 2,
            delay_ms: 250,
            retries: 2,
            window: None,
            rolling: false,
            rolling_per_worker: false,
        }
    }
}

fn input(message: &'static str) -> Error {
    Error::new(ErrorKind::InvalidInput, message)
}

impl CrawlSchedule {
    fn append_args(self, command: &mut Command, https: bool, has_pool: bool) -> io::Result<()> {
        if !(1..=16).contains(&self.jobs) {
            return Err(input("expected jobs from 1 to 16"));
        }
        if self.delay_ms > 60_000 {
            return Err(input("expected delay_ms from 0 to 60000"));
        }
        if self.retries > 5 {
            return Err(input("expected retries from 0 to 5"));
        }
        if self.rolling && self.rolling_per_worker {
            return Err(input("choose only one rolling mode"));
        }
        command.args([
            "--jobs",
            &self.jobs.to_string(),
            "--delay-ms",
            &self.delay_ms.to_string(),
            "--retries",
            &self.retries.to_string(),
        ]);
        let Some(window) = self.window else {
            if self.rolling || self.rolling_per_worker {
                return Err(input("rolling requires a window"));
            }
            return Ok(());
        };
        if self.delay_ms != 0 || self.retries != 0 {
            return Err(input("a window requires zero delay_ms and retries"));
        }
        if https && !has_pool {
            return Err(input("an HTTPS window requires with_https_pool"));
        }
        let max_window = if https { 64 } else { 16 };
        if !(self.jobs..=max_window).contains(&window) {
            return Err(input(
                "window must be at least jobs and at most 16 for HTTP or 64 for HTTPS",
            ));
        }
        if https && self.rolling_per_worker {
            return Err(input("rolling_per_worker requires HTTP"));
        }
        command.args(["--window", &window.to_string()]);
        if self.rolling {
            command.arg("--rolling");
        } else if self.rolling_per_worker {
            command.arg("--rolling-per-worker");
        }
        Ok(())
    }
}

/// A view of a plain or pooled client with a per-request crawl timeout.
/// See [`Spider::with_request_timeout_ms`].
#[derive(Debug, Clone, Copy)]
pub struct CrawlClient<'a> {
    spider: &'a Spider,
    pool: Option<&'a Path>,
    request_timeout_ms: Option<u32>,
}

// Keep the public methods identical for clients with and without an HTTPS helper.
macro_rules! crawl_methods {
    () => {
        /// Set the native `--timeout-ms` for each request in a crawl.
        /// Values outside 1..=120_000 fail before the process starts.
        /// [`Spider::timeout`] still limits each wait for the next stream result.
        pub fn with_request_timeout_ms(&self, ms: u32) -> CrawlClient<'_> {
            CrawlClient {
                request_timeout_ms: Some(ms),
                ..self.crawl_settings()
            }
        }

        /// Start a live crawl of a trusted HTTP(S) URL without credentials.
        /// The configured timeout applies to each call to `next()`, including final shutdown.
        pub fn crawl_pages(&self, url: &str, options: CrawlOptions<'_>) -> io::Result<CrawlStream> {
            self.crawl_settings().start_crawl(url, options, None, false)
        }

        /// Start a [`Self::crawl_pages`] stream with explicit request scheduling.
        /// Invalid schedules return [`ErrorKind::InvalidInput`] before Spider starts.
        pub fn crawl_pages_with_schedule(
            &self,
            url: &str,
            options: CrawlOptions<'_>,
            schedule: CrawlSchedule,
        ) -> io::Result<CrawlStream> {
            self.crawl_settings()
                .start_crawl(url, options, Some(schedule), false)
        }

        /// Stream nonempty articles. The CLI can skip the seed or any linked page.
        /// Read through the final result to detect a partial or empty crawl.
        pub fn crawl_articles(
            &self,
            url: &str,
            options: CrawlOptions<'_>,
        ) -> io::Result<CrawlStream<CrawlArticle>> {
            self.crawl_settings().start_crawl(url, options, None, false)
        }

        /// Stream articles with the same request scheduling as [`Spider::crawl_pages_with_schedule`].
        pub fn crawl_articles_with_schedule(
            &self,
            url: &str,
            options: CrawlOptions<'_>,
            schedule: CrawlSchedule,
        ) -> io::Result<CrawlStream<CrawlArticle>> {
            self.crawl_settings()
                .start_crawl(url, options, Some(schedule), false)
        }

        /// Stream nonempty collections. Set `filter_controls` to omit likely menus and filters.
        /// Read through the final result to detect a partial or empty crawl.
        pub fn crawl_collections(
            &self,
            url: &str,
            options: CrawlOptions<'_>,
            filter_controls: bool,
        ) -> io::Result<CrawlStream<CrawlCollection>> {
            self.crawl_settings()
                .start_crawl(url, options, None, filter_controls)
        }

        /// Stream collections with the same request scheduling as [`Spider::crawl_pages_with_schedule`].
        pub fn crawl_collections_with_schedule(
            &self,
            url: &str,
            options: CrawlOptions<'_>,
            schedule: CrawlSchedule,
            filter_controls: bool,
        ) -> io::Result<CrawlStream<CrawlCollection>> {
            self.crawl_settings()
                .start_crawl(url, options, Some(schedule), filter_controls)
        }
    };
}

/// A crawl client configured with [`Spider::with_https_pool`].
#[derive(Debug, Clone)]
pub struct PooledSpider {
    spider: Spider,
    helper: PathBuf,
}

impl PooledSpider {
    fn crawl_settings(&self) -> CrawlClient<'_> {
        CrawlClient {
            pool: Some(&self.helper),
            ..self.spider.crawl_settings()
        }
    }

    crawl_methods!();
}

/// One accepted page, with its final URL and depth from the seed.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct CrawlPage {
    pub url: String,
    pub html: String,
    pub status: u16,
    pub depth: u8,
}

/// An article and the final URL of the page that supplied it.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct CrawlArticle {
    pub source: String,
    #[serde(deserialize_with = "article_body")]
    pub article: Article,
}

/// A collection and the final URL of the page that supplied it.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct CrawlCollection {
    pub source: String,
    #[serde(deserialize_with = "collection_body")]
    pub collection: Collection,
}

// Decode the inner object with the existing reader types. Their fields are
// all required, so checking the count also rules out unknown fields.
fn body<'de, D: Deserializer<'de>, T: DeserializeOwned>(
    d: D,
    fields: usize,
) -> Result<T, D::Error> {
    let values = unique_fields::<_, serde_json::Value>(d)?;
    // Serde can also read unit enum variants from objects such as {"main": null}.
    // The CLI sends only strings and an integer block count.
    if values.len() != fields || values.iter().any(|(k, v)| k != "blocks" && !v.is_string()) {
        return Err(serde::de::Error::custom("wrong crawl document fields"));
    }
    serde_json::from_value(serde_json::Value::Object(values.into_iter().collect()))
        .map_err(serde::de::Error::custom)
}

fn article_body<'de, D: Deserializer<'de>>(d: D) -> Result<Article, D::Error> {
    body(d, 6)
}

fn collection_body<'de, D: Deserializer<'de>>(d: D) -> Result<Collection, D::Error> {
    body(d, 3)
}

trait Record: DeserializeOwned {
    const NAME: &'static str;
    const FLAG: Option<&'static str>;
    fn source(&self) -> Option<&str>;
    // Reader frames omit empty pages and carry no depth or status.
    fn depth(&self) -> Option<u8> {
        None
    }
}

impl Record for CrawlPage {
    const NAME: &'static str = "page";
    const FLAG: Option<&'static str> = None;

    fn source(&self) -> Option<&str> {
        (self.html.len() <= PAGE_LIMIT && (200..300).contains(&self.status) && self.status != 206)
            .then_some(&self.url)
    }

    fn depth(&self) -> Option<u8> {
        Some(self.depth)
    }
}

impl Record for CrawlArticle {
    const NAME: &'static str = "article";
    const FLAG: Option<&'static str> = Some("--articles");

    fn source(&self) -> Option<&str> {
        let story = &self.article;
        (!story.text.is_empty() && valid_blocks(&story.text, story.blocks)).then_some(&self.source)
    }
}

impl Record for CrawlCollection {
    const NAME: &'static str = "collection";
    const FLAG: Option<&'static str> = Some("--collections");

    fn source(&self) -> Option<&str> {
        let list = &self.collection;
        (!list.text.is_empty() && valid_blocks(&list.text, list.blocks)).then_some(&self.source)
    }
}

/// Exhaust the iterator to verify completion, including errors after the last record.
/// Dropping an open stream cancels its crawl.
#[must_use = "iterate to the end to verify Spider's exit status"]
pub struct CrawlStream<T = CrawlPage> {
    record: std::marker::PhantomData<T>,
    reader: Option<CrawlReader>,
    origin: Origin,
    max_depth: u8,
    limit: usize,
    last_depth: u8,
    seen: HashSet<String>,
}

impl<T> std::fmt::Debug for CrawlStream<T> {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.debug_struct("CrawlStream")
            .field("open", &self.reader.is_some())
            .field("pages", &self.seen.len())
            .finish_non_exhaustive()
    }
}

#[derive(PartialEq, Eq)]
struct Origin {
    https: bool,
    host: String,
    port: u16,
}

// Compare scheme, hostname and effective port without resolving any names.
// Leave path normalization and link resolution to Spider.
fn origin(url: &str) -> Option<Origin> {
    if url.len() > URL_LIMIT || url.bytes().any(|b| b <= b' ' || b == 127 || b == b'\\') {
        return None;
    }
    let (scheme, rest) = url.split_once("://")?;
    let https = match scheme.to_ascii_lowercase().as_str() {
        "http" => false,
        "https" => true,
        _ => return None,
    };
    let authority = rest.split(['/', '?', '#']).next()?;
    let (host, suffix) = if let Some(literal) = authority.strip_prefix('[') {
        let (address, suffix) = literal.split_once(']')?;
        (address.parse::<Ipv6Addr>().ok()?.to_string(), suffix)
    } else {
        let (name, suffix) = authority.split_at(authority.find(':').unwrap_or(authority.len()));
        if name.is_empty()
            || !name
                .bytes()
                .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'.' | b'-' | b'_'))
        {
            return None;
        }
        let name = name.to_ascii_lowercase();
        // The CLI interprets a numeric final label as IPv4 and expands short forms.
        let last = name.strip_suffix('.').unwrap_or(&name).rsplit('.').next()?;
        if (!last.is_empty() && last.bytes().all(|b| b.is_ascii_digit()))
            || last
                .strip_prefix("0x")
                .is_some_and(|s| s.bytes().all(|b| b.is_ascii_hexdigit()))
        {
            name.parse::<Ipv4Addr>().ok()?;
        }
        (name, suffix)
    };
    let port = if suffix.is_empty() {
        if https {
            443
        } else {
            80
        }
    } else {
        let number = suffix.strip_prefix(':')?;
        if !number.bytes().all(|b| b.is_ascii_digit()) {
            return None;
        }
        number.parse::<u16>().ok().filter(|&p| p != 0)?
    };
    Some(Origin { https, host, port })
}

impl Spider {
    fn crawl_settings(&self) -> CrawlClient<'_> {
        CrawlClient {
            spider: self,
            pool: None,
            request_timeout_ms: None,
        }
    }

    crawl_methods!();

    /// Configure a trusted local `spider-pool` executable for HTTPS crawls only.
    /// It runs with your permissions. Never take its path from a request or page.
    pub fn with_https_pool(self, path: impl Into<PathBuf>) -> PooledSpider {
        PooledSpider {
            spider: self,
            helper: path.into(),
        }
    }
}

impl CrawlClient<'_> {
    fn crawl_settings(&self) -> Self {
        *self
    }

    crawl_methods!();

    fn start_crawl<T: Record>(
        self,
        url: &str,
        options: CrawlOptions<'_>,
        schedule: Option<CrawlSchedule>,
        filter_controls: bool,
    ) -> io::Result<CrawlStream<T>> {
        let origin = origin(url).ok_or_else(|| input("invalid HTTP(S) crawl URL"))?;
        if self.spider.timeout.is_zero() {
            return Err(input("expected a positive timeout"));
        }
        if options.depth > 32 {
            return Err(input("expected depth from 0 to 32"));
        }
        if !(1..=1000).contains(&options.limit) {
            return Err(input("expected limit from 1 to 1000"));
        }
        let mut command = Command::new(&self.spider.binary);
        command.args([
            "crawl",
            url,
            "--stream",
            "--depth",
            &options.depth.to_string(),
            "--limit",
            &options.limit.to_string(),
        ]);
        if let Some(follow) = options.follow {
            if follow.len() > 512
                || follow.trim().is_empty()
                || follow.trim_start().starts_with("--")
                || follow.contains('\0')
            {
                return Err(input("invalid follow selector"));
            }
            command.args(["--follow", follow]);
        }
        let pool = self.pool.filter(|_| origin.https);
        if let Some(path) = pool {
            let path = path
                .to_str()
                .ok_or_else(|| input("expected a UTF-8 HTTPS helper path"))?;
            if path.trim().is_empty()
                || path.trim_start().starts_with('-')
                || path.contains("://")
                || path.contains('\0')
            {
                return Err(input("expected a trusted local HTTPS helper path"));
            }
            command.args(["--https-pool", path]);
        }
        if let Some(ms) = self.request_timeout_ms {
            if !(1..=120_000).contains(&ms) {
                return Err(input("expected request_timeout_ms from 1 to 120000"));
            }
            command.args(["--timeout-ms", &ms.to_string()]);
        }
        if let Some(schedule) = schedule {
            schedule.append_args(&mut command, origin.https, pool.is_some())?;
        }
        command.args(T::FLAG);
        if filter_controls {
            command.arg("--filter-controls");
        }
        Ok(CrawlStream {
            record: std::marker::PhantomData,
            reader: Some(CrawlReader::start(command, self.spider.timeout)?),
            origin,
            max_depth: options.depth,
            // Reader frames lack depth, but depth zero permits only the seed.
            limit: if options.depth == 0 { 1 } else { options.limit },
            last_depth: 0,
            seen: HashSet::new(),
        })
    }
}

impl<T> CrawlStream<T> {
    /// Cancel an unfinished crawl and reap its process without checking the exit status.
    pub fn close(&mut self) {
        self.reader = None;
    }

    fn parse(&mut self, raw: &[u8]) -> Option<T>
    where
        T: Record,
    {
        // Serde also accepts structs encoded as arrays. Require an object.
        if raw.iter().find(|b| !b.is_ascii_whitespace()) != Some(&b'{') {
            return None;
        }
        let item: T = serde_json::from_slice(raw).ok()?;
        let url = item.source()?;
        if origin(url)? != self.origin || url.contains('#') || self.seen.len() >= self.limit {
            return None;
        }
        if let Some(depth) = item.depth() {
            if depth > self.max_depth
                || (depth == 0) != self.seen.is_empty()
                || !(self.last_depth..=self.last_depth + 1).contains(&depth)
            {
                return None;
            }
            self.last_depth = depth;
        }
        self.seen.insert(url.to_owned()).then_some(item)
    }
}

impl<T: Record> Iterator for CrawlStream<T> {
    type Item = io::Result<T>;

    fn next(&mut self) -> Option<Self::Item> {
        let mut reader = self.reader.take()?;
        match reader.read_frame(FRAME_LIMIT) {
            Err(error) => Some(Err(error)),
            Ok(None) if self.seen.is_empty() => Some(Err(invalid(if T::FLAG.is_none() {
                "Spider crawl returned no seed page"
            } else {
                "Spider crawl returned no documents"
            }))),
            Ok(None) => None,
            Ok(Some(raw)) => match self.parse(&raw) {
                Some(record) => {
                    self.reader = Some(reader);
                    Some(Ok(record))
                }
                None => Some(Err(invalid(format!(
                    "invalid crawl {} {}",
                    T::NAME,
                    self.seen.len() + 1
                )))),
            },
        }
    }
}

impl<T: Record> std::iter::FusedIterator for CrawlStream<T> {}

#[cfg(test)]
#[test]
fn compare_effective_origins() {
    for (left, right) in [
        ("HTTPS://Example.test:443/a", "https://example.test/"),
        ("http://[0:0:0:0:0:0:0:1]/", "http://[::1]:80/b"),
    ] {
        assert!(origin(left).unwrap() == origin(right).unwrap());
    }
    let seed = origin("https://example.test/").unwrap();
    for other in [
        "https://example.test:80/",
        "http://example.test:443/",
        "https://example.test.evil/",
    ] {
        assert!(seed != origin(other).unwrap());
    }
}
