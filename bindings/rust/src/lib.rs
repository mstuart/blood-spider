//! Read saved HTML with Spider's offline batch protocol.
//!
//! ```no_run
//! use blood_spider::Spider;
//! let spider = Spider::default();
//! let names = spider.css("<h1>Field Notes</h1>", "h1")?;
//! assert_eq!(names, ["Field Notes"]);
//! # Ok::<(), std::io::Error>(())
//! ```
use serde::{de::DeserializeOwned, Deserialize};
use serde_json::Value;
use std::{
    collections::{BTreeMap, BTreeSet},
    env,
    io::{self, Error, ErrorKind, Read, Write},
    path::{Path, PathBuf},
    process::{Command, Stdio},
    thread,
    time::{Duration, Instant},
};

mod session;
pub use session::ExtractSession;

const LINE_LIMIT: usize = 4 * 1024 * 1024;
const OUTPUT_LIMIT: u64 = 64 * 1024 * 1024;
const STDERR_LIMIT: u64 = 16 * 1024;

/// Article metadata and plain text returned by the native reader.
#[derive(Debug, Clone, Deserialize, PartialEq, Eq)]
pub struct Article {
    pub title: String,
    pub author: String,
    pub published: String,
    pub canonical: String,
    pub text: String,
    pub blocks: u64,
}

/// Text of a list or directory, including linked entries.
#[derive(Debug, Clone, Deserialize, PartialEq, Eq)]
pub struct Collection {
    pub text: String,
    pub blocks: u64,
    pub region: CollectionRegion,
}

/// The selected main landmark or the document fallback.
#[derive(Debug, Clone, Deserialize, PartialEq, Eq)]
#[serde(rename_all = "lowercase")]
pub enum CollectionRegion {
    Main,
    Document,
}

/// Each page in a batch retains its original position.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Page<T> {
    /// Includes an empty list for a selector without matches.
    Ok(T),
    /// An article, collection or Markdown body was empty. Metadata is still available.
    Empty(T),
    /// The CLI rejected one record, e.g. because it exceeded a size limit.
    Error(String),
}

impl<T> Page<T> {
    pub fn into_value(self) -> io::Result<T> {
        match self {
            Self::Ok(value) | Self::Empty(value) => Ok(value),
            Self::Error(reason) => Err(invalid(format!("Spider rejected the page ({reason})"))),
        }
    }
}

/// A trusted local file used for every input page. Recovery accepts 75 through 100.
#[derive(Debug, Clone, Copy)]
pub enum Rule<P> {
    Schema(P),
    Baseline(P),
    /// Recover against a single recorded baseline.
    Recover(P, u8),
    /// Check all approved layouts in a memory file.
    Memory(P),
    /// Recover using approved layouts and the given confidence threshold.
    RecoverMemory(P, u8),
}

/// Whether Spider could publish a field. Review retains the original reason.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(from = "String")]
pub enum FieldStatus {
    Ok,
    Recovered,
    Absent,
    Review(String),
}

impl From<String> for FieldStatus {
    fn from(value: String) -> Self {
        match value.as_str() {
            "ok" => Self::Ok,
            "recovered" => Self::Recovered,
            "absent" => Self::Absent,
            _ => Self::Review(value),
        }
    }
}

// A duplicate field could silently replace a rejection with a different value or status.
fn unique_fields<'de, D, T>(deserializer: D) -> Result<BTreeMap<String, T>, D::Error>
where
    D: serde::Deserializer<'de>,
    T: Deserialize<'de>,
{
    struct Fields<T>(std::marker::PhantomData<T>);
    impl<'de, T: Deserialize<'de>> serde::de::Visitor<'de> for Fields<T> {
        type Value = BTreeMap<String, T>;

        fn expecting(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
            f.write_str("an object with unique field names")
        }

        fn visit_map<A: serde::de::MapAccess<'de>>(
            self,
            mut map: A,
        ) -> Result<Self::Value, A::Error> {
            let mut fields = BTreeMap::new();
            while let Some((key, value)) = map.next_entry()? {
                if fields.insert(key, value).is_some() {
                    return Err(serde::de::Error::custom("duplicate field"));
                }
            }
            Ok(fields)
        }
    }
    deserializer.deserialize_map(Fields(std::marker::PhantomData))
}

/// A checked record. Unverified and absent fields have JSON null values.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Row {
    pub key: String,
    pub ok: bool,
    #[serde(deserialize_with = "unique_fields")]
    pub data: BTreeMap<String, Value>,
    #[serde(deserialize_with = "unique_fields")]
    pub status: BTreeMap<String, FieldStatus>,
}

/// One page could not produce rows. Other pages in the batch remain available.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum ExtractError {
    NoRows,
    InvalidKey,
    InvalidHtml,
    Limit,
    InvalidUtf8,
    InvalidJson,
    ExpectedString,
}

/// Each page has one outcome. Review retains all rows, including verified fields.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Extraction {
    Ok(Vec<Row>),
    Review(Vec<Row>),
    Error(ExtractError),
}

fn decode_extraction(line: &str, recovery: bool) -> Option<(Extraction, bool)> {
    #[derive(Deserialize)]
    #[serde(untagged, deny_unknown_fields)]
    enum Reply {
        Rows { ok: bool, rows: Vec<Row> },
        Error { ok: bool, error: ExtractError },
    }
    let (ok, rows) = match serde_json::from_str(line).ok()? {
        Reply::Error { ok: false, error } => return Some((Extraction::Error(error), false)),
        Reply::Error { ok: true, .. } => return None,
        Reply::Rows { ok, rows } => (ok, rows),
    };
    let fields = &rows.first()?.data;
    let mut keys = BTreeSet::new();
    if fields.is_empty() || ok != rows.iter().all(|row| row.ok) {
        return None;
    }
    for row in &rows {
        if row.key.is_empty()
            || !keys.insert(&row.key)
            || !row.data.keys().eq(fields.keys())
            || row.data.len() != row.status.len()
        {
            return None;
        }
        let mut accepted = true;
        for (name, status) in &row.status {
            let value = row.data.get(name)?;
            let valid = match status {
                FieldStatus::Ok | FieldStatus::Recovered => {
                    (recovery || *status == FieldStatus::Ok)
                        && matches!(value, Value::Bool(_) | Value::Number(_) | Value::String(_))
                }
                FieldStatus::Absent => value.is_null(),
                FieldStatus::Review(reason) => {
                    accepted = false;
                    !reason.is_empty() && value.is_null()
                }
            };
            if !valid || name.is_empty() {
                return None;
            }
        }
        if row.ok != accepted {
            return None;
        }
    }
    Some((
        if ok {
            Extraction::Ok(rows)
        } else {
            Extraction::Review(rows)
        },
        ok,
    ))
}

fn invalid(message: impl Into<String>) -> Error {
    Error::new(ErrorKind::InvalidData, message.into())
}

fn decode<T: DeserializeOwned>(line: &str, key: &str) -> Option<Page<T>> {
    let mut row: Value = serde_json::from_str(line).ok()?;
    let ok = row.get("ok")?.as_bool()?;
    if let Some(error) = row.get("error") {
        let reason = error.as_str()?;
        return (!ok && !reason.is_empty() && row.get(key).is_none())
            .then(|| Page::Error(reason.to_owned()));
    }
    let payload = row.get_mut(key)?.take();
    let expected = match key {
        "collection" => {
            let text = payload.get("text")?.as_str()?;
            let blocks = payload.get("blocks")?.as_u64()?;
            if blocks > 20_000 || (text.is_empty() && payload.get("region")? != "document") {
                return None;
            }
            let mut count = 0;
            if !text.is_empty() {
                for part in text.split("\n\n") {
                    count += 1;
                    if count > blocks
                        || part.trim_matches([' ', '\t']).is_empty()
                        || part.contains(['\r', '\n'])
                    {
                        return None;
                    }
                }
            }
            if count != blocks {
                return None;
            }
            !text.is_empty()
        }
        "markdown" => !payload.as_str()?.is_empty(),
        "article" => !payload.get("text")?.as_str()?.is_empty(),
        _ => true,
    };
    if expected != ok {
        return None;
    }
    let value = serde_json::from_value(payload).ok()?;
    Some(if ok {
        Page::Ok(value)
    } else {
        Page::Empty(value)
    })
}

fn read_pipe(pipe: impl Read, limit: u64) -> io::Result<Vec<u8>> {
    let mut data = Vec::new();
    pipe.take(limit + 1).read_to_end(&mut data)?;
    if data.len() as u64 > limit {
        return Err(invalid("Spider exceeded the output limit"));
    }
    Ok(data)
}

// Drain both pipes while writing. A page and its reply can each exceed a pipe
// buffer. Poll the child directly to avoid installing a process-wide SIGCHLD handler.
fn execute(
    command: &mut Command,
    input: &[u8],
    timeout: Duration,
    mode: &str,
) -> io::Result<(String, bool)> {
    let mut child = command
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()?;
    let mut stdin = child.stdin.take().unwrap();
    let stdout = child.stdout.take().unwrap();
    let stderr = child.stderr.take().unwrap();
    thread::scope(|scope| {
        let writer = scope.spawn(move || stdin.write_all(input));
        let output = scope.spawn(move || read_pipe(stdout, OUTPUT_LIMIT));
        let errors = scope.spawn(move || read_pipe(stderr, STDERR_LIMIT));
        let start = Instant::now();
        let code = loop {
            let error = match child.try_wait() {
                Ok(Some(status)) => break status.code(),
                Ok(None) if start.elapsed() < timeout => {
                    thread::sleep(Duration::from_millis(1));
                    continue;
                }
                Ok(None) => Error::new(ErrorKind::TimedOut, "Spider timed out"),
                Err(error) => error,
            };
            let _ = child.kill();
            let _ = child.wait();
            return Err(error);
        };
        let detail = errors.join().unwrap()?;
        let failed = exit_failed(mode, code, &detail)?;
        writer.join().unwrap()?;
        let body = String::from_utf8(output.join().unwrap()?)
            .map_err(|_| invalid("Spider returned invalid UTF-8"))?;
        Ok((body, failed))
    })
}

fn exit_failed(mode: &str, code: Option<i32>, detail: &[u8]) -> io::Result<bool> {
    if !matches!(code, Some(0 | 1)) {
        let status = code.map_or_else(|| "signal".into(), |n| n.to_string());
        return Err(Error::other(format!(
            "Spider batch {mode} failed ({status}) {}",
            String::from_utf8_lossy(detail).trim()
        )));
    }
    Ok(code == Some(1))
}

fn encode_input(pages: &[&str], timeout: Duration) -> io::Result<Vec<u8>> {
    if timeout.is_zero() || pages.len() > 1000 {
        return Err(Error::new(
            ErrorKind::InvalidInput,
            "expected a positive timeout and at most 1000 pages",
        ));
    }
    let too_large = || Error::new(ErrorKind::InvalidInput, "encoded page exceeds 4 MiB");
    let mut input = Vec::new();
    for page in pages {
        // Reject oversized strings before allocating their JSON encoding.
        if page.len() > LINE_LIMIT {
            return Err(too_large());
        }
        let offset = input.len();
        serde_json::to_writer(&mut input, page)?;
        if input.len() - offset > LINE_LIMIT {
            return Err(too_large());
        }
        input.push(b'\n');
        if input.len() > 16 * 1024 * 1024 {
            return Err(Error::new(
                ErrorKind::InvalidInput,
                "split batches larger than 16 MiB",
            ));
        }
    }
    Ok(input)
}

fn decode_batch<T>(
    body: &str,
    count: usize,
    mode: &str,
    decode_line: impl Fn(&str) -> Option<(T, bool)>,
) -> io::Result<(Vec<T>, bool)> {
    if (!body.is_empty() && !body.ends_with('\n')) || body.lines().count() != count {
        return Err(invalid(format!(
            "expected {count} newline-terminated replies"
        )));
    }
    let mut rows = Vec::with_capacity(count);
    let mut all_ok = true;
    for (index, line) in body.lines().enumerate() {
        let (page, ok) = decode_line(line)
            .ok_or_else(|| invalid(format!("invalid {mode} reply for page {}", index + 1)))?;
        all_ok &= ok;
        rows.push(page);
    }
    Ok((rows, all_ok))
}

fn verify_status(failed: bool, all_ok: bool) -> io::Result<()> {
    if failed == all_ok {
        return Err(invalid("Spider exit status disagrees with its replies"));
    }
    Ok(())
}

/// A command configuration. One-shot calls start their own Spider process.
#[derive(Debug, Clone)]
pub struct Spider {
    pub binary: PathBuf,
    pub timeout: Duration,
}

impl Default for Spider {
    fn default() -> Self {
        Self::new(env::var_os("SPIDER_BIN").unwrap_or_else(|| "spider".into()))
    }
}

impl Spider {
    pub fn new(binary: impl Into<PathBuf>) -> Self {
        Self {
            binary: binary.into(),
            timeout: Duration::from_secs(30),
        }
    }

    fn batch<T: DeserializeOwned>(
        &self,
        pages: &[&str],
        mode: &str,
        arg: Option<&str>,
        flag: Option<&str>,
        key: &str,
    ) -> io::Result<Vec<Page<T>>> {
        let mut command = Command::new(&self.binary);
        command.args(["batch", mode]);
        if let Some(value) = arg {
            if value.trim().is_empty() || value.contains('\0') {
                return Err(Error::new(
                    ErrorKind::InvalidInput,
                    "expected a nonempty selector or URL without NUL",
                ));
            }
            if flag.is_some() && value.starts_with("--") {
                return Err(Error::new(
                    ErrorKind::InvalidInput,
                    "a repair selector cannot start with --",
                ));
            }
            command.arg(value);
        }
        command.args(flag);
        self.run(pages, mode, command, |line| {
            let page = decode(line, key)?;
            let ok = matches!(page, Page::Ok(_));
            Some((page, ok))
        })
    }

    fn run<T>(
        &self,
        pages: &[&str],
        mode: &str,
        mut command: Command,
        decode_line: impl Fn(&str) -> Option<(T, bool)>,
    ) -> io::Result<Vec<T>> {
        let input = encode_input(pages, self.timeout)?;
        let (body, failed) = execute(&mut command, &input, self.timeout, mode)?;
        let (rows, all_ok) = decode_batch(&body, pages.len(), mode, decode_line)?;
        verify_status(failed, all_ok)?;
        Ok(rows)
    }

    fn extract_command<P: AsRef<Path>>(&self, rule: Rule<P>) -> io::Result<(Command, bool)> {
        let (flag, path, minimum) = match rule {
            Rule::Schema(path) => ("--schema", path, None),
            Rule::Baseline(path) => ("--baseline", path, None),
            Rule::Recover(path, n @ 75..=100) => ("--baseline", path, Some(n)),
            Rule::Memory(path) => ("--memory", path, None),
            Rule::RecoverMemory(path, n @ 75..=100) => ("--memory", path, Some(n)),
            Rule::Recover(..) | Rule::RecoverMemory(..) => {
                return Err(Error::new(
                    ErrorKind::InvalidInput,
                    "expected recovery threshold 75..100",
                ))
            }
        };
        let path = path.as_ref().as_os_str();
        if path.is_empty() || path.as_encoded_bytes().contains(&0) {
            return Err(Error::new(
                ErrorKind::InvalidInput,
                "expected a nonempty path without NUL",
            ));
        }
        let mut command = Command::new(&self.binary);
        command.args(["batch", "extract", flag]).arg(path);
        if let Some(n) = minimum {
            command.arg("--recover-at").arg(n.to_string());
        }
        Ok((command, minimum.is_some()))
    }

    /// Extract checked records in page order, using one subprocess for the batch.
    pub fn extract_many<P: AsRef<Path>>(
        &self,
        pages: &[&str],
        rule: Rule<P>,
    ) -> io::Result<Vec<Extraction>> {
        let (command, recovery) = self.extract_command(rule)?;
        self.run(pages, "extract", command, |line| {
            decode_extraction(line, recovery)
        })
    }

    /// Extract a single page, retaining the same review and error outcomes as a batch.
    pub fn extract<P: AsRef<Path>>(&self, html: &str, rule: Rule<P>) -> io::Result<Extraction> {
        Ok(self.extract_many(&[html], rule)?.remove(0))
    }

    pub fn css_many(&self, pages: &[&str], selector: &str) -> io::Result<Vec<Page<Vec<String>>>> {
        self.batch(pages, "css", Some(selector), None, "values")
    }

    pub fn xpath_many(
        &self,
        pages: &[&str],
        expression: &str,
    ) -> io::Result<Vec<Page<Vec<String>>>> {
        self.batch(pages, "xpath", Some(expression), None, "values")
    }

    /// Apply the repair parser to every page before CSS selection.
    pub fn css_repaired_many(
        &self,
        pages: &[&str],
        selector: &str,
    ) -> io::Result<Vec<Page<Vec<String>>>> {
        self.batch(
            pages,
            "css",
            Some(selector),
            Some("--repair-html"),
            "values",
        )
    }

    /// Apply the repair parser to every page before XPath selection.
    pub fn xpath_repaired_many(
        &self,
        pages: &[&str],
        expression: &str,
    ) -> io::Result<Vec<Page<Vec<String>>>> {
        self.batch(
            pages,
            "xpath",
            Some(expression),
            Some("--repair-html"),
            "values",
        )
    }

    pub fn links_many(&self, pages: &[&str], base_url: &str) -> io::Result<Vec<Page<Vec<String>>>> {
        self.batch(pages, "links", Some(base_url), None, "links")
    }

    pub fn article_many(&self, pages: &[&str]) -> io::Result<Vec<Page<Article>>> {
        self.batch(pages, "article", None, None, "article")
    }

    pub fn collection_many(&self, pages: &[&str]) -> io::Result<Vec<Page<Collection>>> {
        self.batch(pages, "collection", None, None, "collection")
    }

    pub fn collection_filtered_many(&self, pages: &[&str]) -> io::Result<Vec<Page<Collection>>> {
        self.batch(
            pages,
            "collection",
            None,
            Some("--filter-controls"),
            "collection",
        )
    }

    pub fn markdown_many(&self, pages: &[&str]) -> io::Result<Vec<Page<String>>> {
        self.batch(pages, "markdown", None, None, "markdown")
    }

    /// Keep the position of every page, including pages with no main content.
    pub fn markdown_main_many(&self, pages: &[&str]) -> io::Result<Vec<Page<String>>> {
        self.batch(pages, "markdown", None, Some("--main"), "markdown")
    }

    pub fn css(&self, html: &str, selector: &str) -> io::Result<Vec<String>> {
        self.css_many(&[html], selector)?.remove(0).into_value()
    }

    pub fn xpath(&self, html: &str, expression: &str) -> io::Result<Vec<String>> {
        self.xpath_many(&[html], expression)?.remove(0).into_value()
    }

    /// Select with the repair parser. It keeps the first duplicate attribute.
    ///
    /// ```
    /// use blood_spider::Spider;
    /// let spider = Spider::default();
    /// let html = "<li data-id=A data-id=B>Oak";
    /// assert_eq!(spider.css_repaired(html, "li::attr(data-id)")?, ["A"]);
    /// assert_eq!(spider.xpath_repaired(html, "//li/@data-id")?, ["A"]);
    /// # Ok::<(), std::io::Error>(())
    /// ```
    pub fn css_repaired(&self, html: &str, selector: &str) -> io::Result<Vec<String>> {
        self.css_repaired_many(&[html], selector)?
            .remove(0)
            .into_value()
    }

    /// Select with XPath after repairing the HTML.
    pub fn xpath_repaired(&self, html: &str, expression: &str) -> io::Result<Vec<String>> {
        self.xpath_repaired_many(&[html], expression)?
            .remove(0)
            .into_value()
    }

    pub fn links(&self, html: &str, base_url: &str) -> io::Result<Vec<String>> {
        self.links_many(&[html], base_url)?.remove(0).into_value()
    }

    pub fn article(&self, html: &str) -> io::Result<Article> {
        self.article_many(&[html])?.remove(0).into_value()
    }

    pub fn collection(&self, html: &str) -> io::Result<Collection> {
        self.collection_many(&[html])?.remove(0).into_value()
    }

    pub fn collection_filtered(&self, html: &str) -> io::Result<Collection> {
        self.collection_filtered_many(&[html])?
            .remove(0)
            .into_value()
    }

    /// Return Markdown without likely navigation and other surrounding content.
    ///
    /// ```
    /// use blood_spider::Spider;
    /// assert_eq!(Spider::default().markdown_main("<nav>Home</nav>")?, "");
    /// # Ok::<(), std::io::Error>(())
    /// ```
    pub fn markdown_main(&self, html: &str) -> io::Result<String> {
        self.markdown_main_many(&[html])?.remove(0).into_value()
    }

    pub fn markdown(&self, html: &str) -> io::Result<String> {
        self.markdown_many(&[html])?.remove(0).into_value()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn check_extraction_protocol() {
        let review = r#"{"ok":false,"rows":[{"key":"A","ok":false,"data":{"x":null},"status":{"x":"drift"}}]}"#;
        let confirmed = review
            .replace("false", "true")
            .replace("drift", "recovered")
            .replace("null", "false");
        assert!(matches!(
            decode_extraction(review, false),
            Some((Extraction::Review(_), false))
        ));
        assert!(matches!(
            decode_extraction(&confirmed, true),
            Some((Extraction::Ok(_), true))
        ));
        assert!(decode_extraction(&confirmed, false).is_none());
        assert_eq!(
            decode_extraction(r#"{"ok":false,"error":"invalid_key"}"#, false),
            Some((Extraction::Error(ExtractError::InvalidKey), false))
        );
        for malformed in [
            review.replace("null", "42"),
            review.replace("null", r#"42,"x":null"#),
            review.replace(r#""drift""#, r#""ok","x":"drift""#),
            review.replace("drift", "absent"),
            review.replacen("false", "true", 1),
            review.replace("\"x\":null", "\"y\":null"),
            confirmed.replace(":false", ":null"),
            confirmed.replace(":false", ":[1]"),
            r#"{"ok":true,"rows":[]}"#.into(),
            r#"{"ok":true,"error":"no_rows"}"#.into(),
            r#"{"ok":false,"error":"no_rows","rows":[]}"#.into(),
        ] {
            assert!(decode_extraction(&malformed, true).is_none(), "{malformed}");
        }
    }
}
