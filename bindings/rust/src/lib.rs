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
    env,
    io::{self, Error, ErrorKind, Read, Write},
    path::PathBuf,
    process::{Command, Stdio},
    thread,
    time::{Duration, Instant},
};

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

/// Each page in a batch retains its original position.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Page<T> {
    /// Includes an empty list for a selector without matches.
    Ok(T),
    /// An article or Markdown body was empty. Metadata is still available.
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
        let output = scope.spawn(move || read_pipe(stdout, 64 * 1024 * 1024));
        let errors = scope.spawn(move || read_pipe(stderr, 16 * 1024));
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
        if !matches!(code, Some(0 | 1)) {
            let status = code.map_or_else(|| "signal".into(), |n| n.to_string());
            return Err(Error::other(format!(
                "Spider batch {mode} failed ({status}) {}",
                String::from_utf8_lossy(&detail).trim()
            )));
        }
        writer.join().unwrap()?;
        let body = String::from_utf8(output.join().unwrap()?)
            .map_err(|_| invalid("Spider returned invalid UTF-8"))?;
        Ok((body, code == Some(1)))
    })
}

/// A command configuration. Each method starts one local Spider process.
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
            command.arg(value);
        }
        if self.timeout.is_zero() || pages.len() > 1000 {
            return Err(Error::new(
                ErrorKind::InvalidInput,
                "expected a positive timeout and at most 1000 pages",
            ));
        }
        let mut input = Vec::new();
        for page in pages {
            let offset = input.len();
            serde_json::to_writer(&mut input, page)?;
            if input.len() - offset > 4 * 1024 * 1024 {
                return Err(Error::new(
                    ErrorKind::InvalidInput,
                    "encoded page exceeds 4 MiB",
                ));
            }
            input.push(b'\n');
            if input.len() > 16 * 1024 * 1024 {
                return Err(Error::new(
                    ErrorKind::InvalidInput,
                    "split batches larger than 16 MiB",
                ));
            }
        }
        let (body, failed) = execute(&mut command, &input, self.timeout, mode)?;
        if (!body.is_empty() && !body.ends_with('\n')) || body.lines().count() != pages.len() {
            return Err(invalid(format!(
                "expected {} newline-terminated replies",
                pages.len()
            )));
        }
        let rows: Vec<_> = body
            .lines()
            .enumerate()
            .map(|(i, line)| {
                decode(line, key)
                    .ok_or_else(|| invalid(format!("invalid {mode} reply for page {}", i + 1)))
            })
            .collect::<io::Result<_>>()?;
        if failed != rows.iter().any(|row| !matches!(row, Page::Ok(_))) {
            return Err(invalid("Spider exit status disagrees with its replies"));
        }
        Ok(rows)
    }

    pub fn css_many(&self, pages: &[&str], selector: &str) -> io::Result<Vec<Page<Vec<String>>>> {
        self.batch(pages, "css", Some(selector), "values")
    }

    pub fn xpath_many(
        &self,
        pages: &[&str],
        expression: &str,
    ) -> io::Result<Vec<Page<Vec<String>>>> {
        self.batch(pages, "xpath", Some(expression), "values")
    }

    pub fn links_many(&self, pages: &[&str], base_url: &str) -> io::Result<Vec<Page<Vec<String>>>> {
        self.batch(pages, "links", Some(base_url), "links")
    }

    pub fn article_many(&self, pages: &[&str]) -> io::Result<Vec<Page<Article>>> {
        self.batch(pages, "article", None, "article")
    }

    pub fn markdown_many(&self, pages: &[&str]) -> io::Result<Vec<Page<String>>> {
        self.batch(pages, "markdown", None, "markdown")
    }

    pub fn css(&self, html: &str, selector: &str) -> io::Result<Vec<String>> {
        self.css_many(&[html], selector)?.remove(0).into_value()
    }

    pub fn xpath(&self, html: &str, expression: &str) -> io::Result<Vec<String>> {
        self.xpath_many(&[html], expression)?.remove(0).into_value()
    }

    pub fn links(&self, html: &str, base_url: &str) -> io::Result<Vec<String>> {
        self.links_many(&[html], base_url)?.remove(0).into_value()
    }

    pub fn article(&self, html: &str) -> io::Result<Article> {
        self.article_many(&[html])?.remove(0).into_value()
    }

    pub fn markdown(&self, html: &str) -> io::Result<String> {
        self.markdown_many(&[html])?.remove(0).into_value()
    }
}
