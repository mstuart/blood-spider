//! Live, same-origin crawling with a single streaming CLI process.
use super::{invalid, session::CrawlReader, Spider};
use serde::Deserialize;
use std::{
    collections::HashSet,
    io::{self, Error, ErrorKind},
    net::{Ipv4Addr, Ipv6Addr},
    process::Command,
};

const PAGE_LIMIT: usize = 2 * 1024 * 1024;
const URL_LIMIT: usize = 8192;
// A JSON escape can take six bytes for a single input byte.
const FRAME_LIMIT: usize = 6 * (PAGE_LIMIT + URL_LIMIT) + 1024;

/// Options for [`Spider::crawl_pages`]. Only these crawl flags are supported.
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

/// One accepted page, with its final URL and depth from the seed.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct CrawlPage {
    pub url: String,
    pub html: String,
    pub status: u16,
    pub depth: u8,
}

/// Exhaust the iterator to verify completion, including errors after the last page.
/// Dropping an open stream cancels its crawl.
#[must_use = "iterate to the end to verify Spider's exit status"]
pub struct CrawlStream {
    reader: Option<CrawlReader>,
    origin: Origin,
    max_depth: u8,
    limit: usize,
    last_depth: u8,
    seen: HashSet<String>,
}

impl std::fmt::Debug for CrawlStream {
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
    /// Start a live crawl of a trusted HTTP(S) URL without credentials.
    /// The configured timeout applies to each call to `next()`, including final shutdown.
    pub fn crawl_pages(&self, url: &str, options: CrawlOptions<'_>) -> io::Result<CrawlStream> {
        let input = |message| Error::new(ErrorKind::InvalidInput, message);
        let origin = origin(url).ok_or_else(|| input("invalid HTTP(S) crawl URL"))?;
        if self.timeout.is_zero() {
            return Err(input("expected a positive timeout"));
        }
        if options.depth > 32 {
            return Err(input("expected depth from 0 to 32"));
        }
        if !(1..=1000).contains(&options.limit) {
            return Err(input("expected limit from 1 to 1000"));
        }
        let mut command = Command::new(&self.binary);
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
        Ok(CrawlStream {
            reader: Some(CrawlReader::start(command, self.timeout)?),
            origin,
            max_depth: options.depth,
            limit: options.limit,
            last_depth: 0,
            seen: HashSet::new(),
        })
    }
}

impl CrawlStream {
    /// Cancel an unfinished crawl and reap its process without checking the exit status.
    pub fn close(&mut self) {
        self.reader = None;
    }

    fn page(&mut self, raw: &[u8]) -> Option<CrawlPage> {
        // Serde also accepts structs encoded as arrays. Require an object.
        if raw.iter().find(|b| !b.is_ascii_whitespace()) != Some(&b'{') {
            return None;
        }
        let page: CrawlPage = serde_json::from_slice(raw).ok()?;
        if origin(&page.url)? != self.origin
            || page.url.contains('#')
            || page.html.len() > PAGE_LIMIT
            || !(200..300).contains(&page.status)
            || page.status == 206
            || page.depth > self.max_depth
            || (page.depth == 0) != self.seen.is_empty()
            || !(self.last_depth..=self.last_depth + 1).contains(&page.depth)
            || self.seen.len() >= self.limit
            || !self.seen.insert(page.url.clone())
        {
            return None;
        }
        self.last_depth = page.depth;
        Some(page)
    }
}

impl Iterator for CrawlStream {
    type Item = io::Result<CrawlPage>;

    fn next(&mut self) -> Option<Self::Item> {
        let mut reader = self.reader.take()?;
        match reader.read_frame(FRAME_LIMIT) {
            Err(error) => Some(Err(error)),
            Ok(None) if self.seen.is_empty() => {
                Some(Err(invalid("Spider crawl returned no seed page")))
            }
            Ok(None) => None,
            Ok(Some(raw)) => match self.page(&raw) {
                Some(page) => {
                    self.reader = Some(reader);
                    Some(Ok(page))
                }
                None => Some(Err(invalid(format!(
                    "invalid crawl page {}",
                    self.seen.len() + 1
                )))),
            },
        }
    }
}

impl std::iter::FusedIterator for CrawlStream {}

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
