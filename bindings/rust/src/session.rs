//! Bounded subprocess I/O for offline batches, persistent sessions and live crawls.
use super::{
    decode_batch, decode_extraction, decode_extraction_line, decode_page, encode_input,
    exit_failed, invalid, jsonld, read_pipe, readers::Reader, verify_status, ArchivePage,
    Extraction, InputPage, JsonLdPage, JsonLdReport, Page, Rule, Spider, OUTPUT_LIMIT,
    STDERR_LIMIT,
};
use std::{
    io::{self, BufRead, BufReader, Error, ErrorKind, Read, Write},
    path::Path,
    process::{Child, Command, ExitStatus, Stdio},
    sync::mpsc::{self, Receiver, RecvTimeoutError, SyncSender},
    thread,
    time::{Duration, Instant},
};

/// A single batch worker with a fixed rule. Call [`close`](Self::close) to
/// verify the final status. Dropping an open session aborts its worker.
#[must_use = "call close() to verify Spider's cumulative exit status"]
#[derive(Debug)]
pub struct ExtractSession {
    batch: BatchSession,
    recovery: bool,
}

/// Resolve links from saved pages using each page's original URL.
/// Call [`close`](Self::close) to verify the cumulative exit status.
#[must_use = "call close() to verify Spider's cumulative exit status"]
#[derive(Debug)]
pub struct ArchiveSession {
    batch: BatchSession,
}

/// Read inline JSON-LD with one optional type filter across calls.
/// Call [`close`](Self::close) to verify the cumulative exit status.
#[must_use = "call close() to verify Spider's cumulative exit status"]
#[derive(Debug)]
pub struct JsonLdSession {
    batch: BatchSession,
}

/// Convert saved pages with a fixed Markdown mode across calls.
/// Call [`close`](Self::close) to verify the cumulative exit status.
#[must_use = "call close() to verify Spider's cumulative exit status"]
#[derive(Debug)]
pub struct MarkdownSession {
    batch: BatchSession,
}

/// Read prose as plain text or Markdown across calls.
/// Call [`close`](Self::close) to verify the cumulative exit status.
#[must_use = "call close() to verify Spider's cumulative exit status"]
#[derive(Debug)]
pub struct ProseSession {
    batch: BatchSession,
    key: &'static str,
}

struct BatchSession {
    mode: &'static str,
    worker: Option<Worker>,
    all_ok: bool,
}

impl std::fmt::Debug for BatchSession {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.debug_struct("BatchSession")
            .field("open", &self.worker.is_some())
            .field("mode", &self.mode)
            .finish_non_exhaustive()
    }
}

impl Spider {
    /// Start an offline worker for multiple calls with one schema, baseline or memory.
    /// The CLI reports file errors on the first exchange or on close.
    pub fn extract_session<P: AsRef<Path>>(&self, rule: Rule<P>) -> io::Result<ExtractSession> {
        let (command, recovery) = self.extract_command(rule)?;
        Ok(ExtractSession {
            batch: BatchSession::start("extract", command, self.timeout)?,
            recovery,
        })
    }

    /// Start one JSON-LD worker. Use None for root objects and graph members.
    pub fn jsonld_session(&self, type_name: Option<&str>) -> io::Result<JsonLdSession> {
        let command = self.jsonld_command(type_name)?;
        Ok(JsonLdSession {
            batch: BatchSession::start("jsonld", command, self.timeout)?,
        })
    }

    /// Start an offline links worker for multiple batches of saved pages.
    pub fn archive_session(&self) -> io::Result<ArchiveSession> {
        let mut command = Command::new(&self.binary);
        command.args(["batch", "links"]);
        Ok(ArchiveSession {
            batch: BatchSession::start("links", command, self.timeout)?,
        })
    }
}

fn closed() -> Error {
    Error::new(ErrorKind::BrokenPipe, "Spider session is closed")
}

impl ExtractSession {
    /// Extract one page. A page error or a review leaves the worker usable.
    pub fn extract(&mut self, html: &str) -> io::Result<Extraction> {
        Ok(self.extract_many(&[html])?.remove(0))
    }

    /// Process a batch in order. Invalid local input is rejected before writing.
    /// A transport or protocol error permanently shuts down this session.
    pub fn extract_many(&mut self, pages: &[&str]) -> io::Result<Vec<Extraction>> {
        let recovery = self.recovery;
        self.batch
            .run(pages, |line| decode_extraction(line, recovery))
    }

    /// Preserve numeric tokens in validated native replies without line endings.
    pub fn extract_lines(&mut self, pages: &[&str]) -> io::Result<Vec<String>> {
        let recovery = self.recovery;
        self.batch
            .run(pages, |line| decode_extraction_line(line, recovery))
    }

    /// Close stdin and check the entire stream, including replies to earlier calls.
    pub fn close(self) -> io::Result<()> {
        self.batch.close()
    }
}

impl JsonLdSession {
    /// Keep any script issues in the report. A rejected page leaves the worker usable.
    pub fn jsonld(&mut self, html: &str) -> io::Result<JsonLdReport> {
        self.jsonld_many(&[html])?.remove(0).into_report()
    }

    /// Return reports and page errors in input order.
    pub fn jsonld_many(&mut self, pages: &[&str]) -> io::Result<Vec<JsonLdPage>> {
        self.batch.run(pages, jsonld::decode)
    }

    /// Preserve numeric tokens in validated native replies without line endings.
    pub fn jsonld_lines(&mut self, pages: &[&str]) -> io::Result<Vec<String>> {
        self.batch.run(pages, jsonld::decode_line)
    }

    /// Close stdin and check the cumulative status across all calls.
    pub fn close(self) -> io::Result<()> {
        self.batch.close()
    }
}

impl ProseSession {
    pub(super) fn start(settings: (&Spider, bool), reader: Reader) -> io::Result<Self> {
        Ok(Self {
            batch: BatchSession::reader(settings, reader)?,
            key: reader.key,
        })
    }

    /// Read one page using the session's output format.
    pub fn prose(&mut self, html: &str) -> io::Result<String> {
        self.prose_many(&[html])?.remove(0).into_value()
    }

    /// Keep empty output and page errors distinct in input order.
    pub fn prose_many(&mut self, pages: &[&str]) -> io::Result<Vec<Page<String>>> {
        let key = self.key;
        self.batch.run(pages, |line| decode_page(line, key))
    }

    /// Close stdin and check the cumulative status across all calls.
    pub fn close(self) -> io::Result<()> {
        self.batch.close()
    }
}

impl MarkdownSession {
    pub(super) fn start(settings: (&Spider, bool), reader: Reader) -> io::Result<Self> {
        Ok(Self {
            batch: BatchSession::reader(settings, reader)?,
        })
    }

    /// Return Markdown, including empty output, or an error for a rejected page.
    pub fn markdown(&mut self, html: &str) -> io::Result<String> {
        self.markdown_many(&[html])?.remove(0).into_value()
    }

    /// Keep empty output and page errors distinct in input order.
    pub fn markdown_many(&mut self, pages: &[&str]) -> io::Result<Vec<Page<String>>> {
        self.batch.run(pages, |line| decode_page(line, "markdown"))
    }

    /// Close stdin and check the cumulative status across all calls.
    pub fn close(self) -> io::Result<()> {
        self.batch.close()
    }
}

impl ArchiveSession {
    /// Resolve one saved page. A rejected page returns an error and leaves the worker usable.
    pub fn links(&mut self, html: &str, base_url: &str) -> io::Result<Vec<String>> {
        self.archive_links(&[ArchivePage {
            url: base_url,
            html,
        }])?
        .remove(0)
        .into_value()
    }

    /// Resolve links in input order, keeping page errors separate from process failures.
    pub fn archive_links(
        &mut self,
        pages: &[ArchivePage<'_>],
    ) -> io::Result<Vec<Page<Vec<String>>>> {
        self.batch.run(pages, |line| decode_page(line, "links"))
    }

    /// Close stdin and check the entire stream, including replies to earlier calls.
    pub fn close(self) -> io::Result<()> {
        self.batch.close()
    }
}

impl BatchSession {
    fn reader((spider, large): (&Spider, bool), reader: Reader) -> io::Result<Self> {
        Self::start(reader.mode, reader.command(spider, large), spider.timeout)
    }

    fn start(mode: &'static str, command: Command, timeout: Duration) -> io::Result<Self> {
        if timeout.is_zero() {
            return Err(Error::new(
                ErrorKind::InvalidInput,
                "expected a positive timeout",
            ));
        }
        Ok(Self {
            mode,
            worker: Some(Worker::start(command, timeout)?),
            all_ok: true,
        })
    }

    fn run<T>(
        &mut self,
        pages: &[impl InputPage],
        decode_line: impl Fn(&str) -> Option<(T, bool)>,
    ) -> io::Result<Vec<T>> {
        let worker = self.worker.as_mut().ok_or_else(closed)?;
        let input = encode_input(pages, worker.timeout)?;
        let result = worker
            .exchange(input, pages.len(), self.mode)
            .and_then(|body| {
                let text = std::str::from_utf8(&body)
                    .map_err(|_| invalid("Spider returned invalid UTF-8"))?;
                decode_batch(text, pages.len(), self.mode, decode_line)
            });
        match result {
            Ok((rows, ok)) => {
                self.all_ok &= ok;
                Ok(rows)
            }
            Err(error) => {
                self.worker = None;
                Err(error)
            }
        }
    }

    fn close(mut self) -> io::Result<()> {
        let worker = self.worker.as_mut().ok_or_else(closed)?;
        let premature = worker.eof || worker.try_wait()?.is_some();
        // Drain diagnostics first so a rejected rule keeps its CLI error.
        let failed = worker.complete(Instant::now(), self.mode, None)?;
        if premature {
            return Err(invalid(format!(
                "Spider {} exited before the session ended",
                self.mode
            )));
        }
        verify_status(failed, self.all_ok)
    }
}

// Each pipe needs its own pump. A large response may fill stdout before
// Spider has read the rest of the request. Bounded channels apply backpressure
// even if the caller pauses between batches.
enum Event {
    Written(io::Result<()>),
    Output(Vec<u8>),
    Diagnostics(Vec<u8>),
    Failed(Error),
}

struct Worker {
    child: Child,
    requests: Option<SyncSender<Vec<u8>>>,
    events: Receiver<Event>,
    timeout: Duration,
    eof: bool,
    diagnostics: Option<Vec<u8>>,
    #[cfg(unix)]
    group_armed: bool,
}

impl Worker {
    fn start(command: Command, timeout: Duration) -> io::Result<Self> {
        Self::spawn(command, timeout, None)
    }

    fn spawn(
        mut command: Command,
        timeout: Duration,
        frames: Option<Receiver<usize>>,
    ) -> io::Result<Self> {
        let crawl = frames.is_some();
        #[cfg(unix)]
        {
            use std::os::unix::process::CommandExt;
            // Offline wrappers can also leave helpers holding the worker's pipes.
            command.process_group(0);
        }
        let child = command
            .stdin(if crawl { Stdio::null() } else { Stdio::piped() })
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .spawn()?;
        let (events, received) = mpsc::sync_channel(4);
        // Arm Drop before starting any threads, including partial startup.
        let mut worker = Self {
            child,
            requests: None,
            events: received,
            timeout,
            eof: false,
            diagnostics: None,
            #[cfg(unix)]
            group_armed: true,
        };
        let stderr_limit = if crawl { 1024 * 1024 } else { STDERR_LIMIT };
        let stderr = worker.child.stderr.take().unwrap();
        let errors = events.clone();
        thread::Builder::new().spawn(move || {
            let event = match read_pipe(stderr, stderr_limit) {
                Ok(bytes) => Event::Diagnostics(bytes),
                Err(error) => Event::Failed(error),
            };
            let _ = errors.send(event);
        })?;
        let mut stdout = worker.child.stdout.take().unwrap();
        if let Some(frames) = frames {
            thread::Builder::new().spawn(move || {
                let mut stream = BufReader::new(stdout);
                for limit in frames {
                    match read_frame(&mut stream, limit) {
                        Ok(bytes) => {
                            let eof = bytes.is_empty();
                            if events.send(Event::Output(bytes)).is_err() || eof {
                                break;
                            }
                        }
                        Err(error) => {
                            let _ = events.send(Event::Failed(error));
                            break;
                        }
                    }
                }
            })?;
            return Ok(worker);
        }

        let output = events.clone();
        thread::Builder::new().spawn(move || {
            let mut buf = [0; 16384];
            loop {
                let n = match stdout.read(&mut buf) {
                    Ok(n) => n,
                    Err(e) if e.kind() == ErrorKind::Interrupted => continue,
                    Err(e) => {
                        let _ = output.send(Event::Failed(e));
                        break;
                    }
                };
                if output.send(Event::Output(buf[..n].to_vec())).is_err() || n == 0 {
                    break;
                }
            }
        })?;
        let (requests, batches) = mpsc::sync_channel::<Vec<u8>>(1);
        worker.requests = Some(requests);
        let mut stdin = worker.child.stdin.take().unwrap();
        thread::Builder::new().spawn(move || {
            for batch in batches {
                let result = stdin.write_all(&batch);
                let failed = result.is_err();
                if events.send(Event::Written(result)).is_err() || failed {
                    break;
                }
            }
        })?;
        Ok(worker)
    }

    fn try_wait(&mut self) -> io::Result<Option<ExitStatus>> {
        let status = self.child.try_wait();
        // Even the early exit check in close() can reap the group leader.
        // Never signal a group by a potentially reused ID.
        #[cfg(unix)]
        if !matches!(status, Ok(None)) {
            self.group_armed = false;
        }
        status
    }

    fn remaining(&self, start: Instant) -> io::Result<Duration> {
        self.timeout
            .checked_sub(start.elapsed())
            .filter(|left| !left.is_zero())
            .ok_or_else(|| Error::new(ErrorKind::TimedOut, "Spider timed out"))
    }

    fn receive(&self, start: Instant) -> io::Result<Event> {
        self.events
            .recv_timeout(self.remaining(start)?)
            .map_err(|e| match e {
                RecvTimeoutError::Timeout => Error::new(ErrorKind::TimedOut, "Spider timed out"),
                RecvTimeoutError::Disconnected => closed(),
            })
    }

    fn exchange(&mut self, input: Vec<u8>, count: usize, mode: &str) -> io::Result<Vec<u8>> {
        let start = Instant::now();
        // Never treat unexpected output from the previous call as a new reply.
        while let Ok(event) = self.events.try_recv() {
            match event {
                Event::Diagnostics(bytes) => self.diagnostics = Some(bytes),
                Event::Failed(error) => return Err(error),
                Event::Output(chunk) if chunk.is_empty() => {
                    self.eof = true;
                }
                _ => return Err(invalid("unexpected Spider output between batches")),
            }
        }
        if self.eof {
            self.complete(start, mode, None)?;
            return Err(closed());
        }
        if count == 0 {
            return Ok(Vec::new());
        }
        // Exactly one outstanding write. Wait for its confirmation as well
        // as the last reply, so no pipe operation crosses a call boundary.
        self.requests
            .as_ref()
            .ok_or_else(closed)?
            .try_send(input)
            .map_err(|_| closed())?;
        let mut body = Vec::new();
        let mut lines = 0;
        let mut written = false;
        while !written || lines < count {
            match self.receive(start)? {
                Event::Written(Ok(())) => written = true,
                Event::Written(Err(error)) => {
                    self.complete(start, mode, None)?;
                    return Err(error);
                }
                Event::Diagnostics(bytes) => self.diagnostics = Some(bytes),
                Event::Failed(error) => return Err(error),
                Event::Output(chunk) if chunk.is_empty() => {
                    self.eof = true;
                    // The last frame can arrive before the writer's acknowledgment.
                    if lines == count {
                        continue;
                    }
                    self.complete(start, mode, None)?;
                    return Err(invalid(format!(
                        "expected {count} newline-terminated replies"
                    )));
                }
                Event::Output(chunk) => {
                    if body.len() + chunk.len() > OUTPUT_LIMIT as usize {
                        return Err(invalid("Spider exceeded the output limit"));
                    }
                    lines += chunk.iter().filter(|&&b| b == b'\n').count();
                    if lines > count || (lines == count && !chunk.ends_with(b"\n")) {
                        return Err(invalid("unexpected extra Spider output"));
                    }
                    body.extend_from_slice(&chunk);
                }
            }
        }
        Ok(body)
    }

    // Closing a persistent session permits no additional output. A one-shot
    // batch still needs its write result and all the replies up to EOF.
    fn complete(
        &mut self,
        start: Instant,
        mode: &str,
        mut batch: Option<&mut Vec<u8>>,
    ) -> io::Result<bool> {
        self.requests.take();
        let mut written = None;
        while !self.eof || self.diagnostics.is_none() || (batch.is_some() && written.is_none()) {
            match self.receive(start)? {
                Event::Output(bytes) if bytes.is_empty() => self.eof = true,
                Event::Output(bytes) => {
                    let output = batch
                        .as_mut()
                        .ok_or_else(|| invalid("unexpected extra Spider output"))?;
                    if output.len() + bytes.len() > OUTPUT_LIMIT as usize {
                        return Err(invalid("Spider exceeded the output limit"));
                    }
                    output.extend_from_slice(&bytes);
                }
                Event::Diagnostics(bytes) => self.diagnostics = Some(bytes),
                Event::Failed(error) => return Err(error),
                Event::Written(result) => written = Some(result),
            }
        }
        loop {
            if let Some(status) = self.try_wait()? {
                let failed =
                    exit_failed(mode, status.code(), self.diagnostics.as_deref().unwrap())?;
                if batch.is_some() {
                    written.unwrap()?;
                }
                return Ok(failed);
            }
            thread::sleep(self.remaining(start)?.min(Duration::from_millis(1)));
        }
    }
}

fn read_frame(stream: &mut impl BufRead, limit: usize) -> io::Result<Vec<u8>> {
    let mut bytes = Vec::new();
    stream
        .take(limit as u64 + 1)
        .read_until(b'\n', &mut bytes)?;
    if bytes.len() > limit {
        return Err(invalid("crawl frame exceeds the size limit"));
    }
    if !bytes.is_empty() && !bytes.ends_with(b"\n") {
        return Err(invalid("unterminated crawl frame"));
    }
    Ok(bytes)
}

// Request one bounded line at a time. Between calls only the OS pipe and
// BufReader can hold unread stdout, while the stderr pump keeps draining.
pub(super) struct CrawlReader {
    requests: SyncSender<usize>,
    worker: Worker,
}

impl CrawlReader {
    pub(super) fn start(command: Command, timeout: Duration) -> io::Result<Self> {
        let (requests, frames) = mpsc::sync_channel(1);
        Ok(Self {
            requests,
            worker: Worker::spawn(command, timeout, Some(frames))?,
        })
    }

    pub(super) fn read_frame(&mut self, limit: usize) -> io::Result<Option<Vec<u8>>> {
        let start = Instant::now();
        self.requests.try_send(limit).map_err(|_| closed())?;
        loop {
            match self.worker.receive(start)? {
                Event::Output(bytes) if bytes.is_empty() => {
                    self.worker.eof = true;
                    self.worker.complete(start, "crawl", None)?;
                    return Ok(None);
                }
                Event::Output(bytes) => return Ok(Some(bytes)),
                Event::Diagnostics(bytes) => self.worker.diagnostics = Some(bytes),
                Event::Failed(error) => return Err(error),
                Event::Written(_) => unreachable!("crawl has no stdin"),
            }
        }
    }
}

// Use the same bounded pumps and deadline for one-shot requests as for
// sessions. A child can exit while an inherited pipe is still open.
pub(super) fn execute(
    command: Command,
    input: Vec<u8>,
    timeout: Duration,
    mode: &str,
) -> io::Result<(String, bool)> {
    let mut worker = Worker::start(command, timeout)?;
    let start = Instant::now();
    worker
        .requests
        .as_ref()
        .unwrap()
        .try_send(input)
        .map_err(|_| closed())?;
    let mut output = Vec::new();
    let failed = worker.complete(start, mode, Some(&mut output))?;
    let body = String::from_utf8(output).map_err(|_| invalid("Spider returned invalid UTF-8"))?;
    Ok((body, failed))
}

impl Drop for Worker {
    fn drop(&mut self) {
        self.requests.take();
        #[cfg(unix)]
        if self.group_armed {
            // SAFETY: the process group belongs to this unreaped child. Its
            // ID cannot be reused until wait. Cancel any helpers too.
            unsafe {
                libc::killpg(self.child.id() as libc::pid_t, libc::SIGKILL);
            }
        }
        let _ = self.child.kill();
        let _ = self.child.wait();
    }
}

#[cfg(all(test, unix))]
#[test]
fn offline_cancellation_releases_inherited_pipes() -> io::Result<()> {
    for timeout in [false, true] {
        let mut command = Command::new("sh");
        command.args(["-c", "sleep 10 & echo ready"]);
        let mut worker = Worker::start(command, Duration::from_secs(5))?;
        // The helper now owns copies of both output pipes.
        assert!(matches!(worker.receive(Instant::now())?, Event::Output(_)));
        if timeout {
            worker.timeout = Duration::from_millis(100);
            let error = worker
                .complete(Instant::now(), "extract", None)
                .unwrap_err();
            assert_eq!(error.kind(), ErrorKind::TimedOut);
        }

        // All pumps must release their senders well before the helper's sleep ends.
        let events = std::mem::replace(&mut worker.events, mpsc::channel().1);
        drop(worker);
        loop {
            match events.recv_timeout(Duration::from_secs(2)) {
                Ok(_) => continue,
                Err(RecvTimeoutError::Disconnected) => break,
                Err(RecvTimeoutError::Timeout) => panic!("blocked pipe after cancellation"),
            }
        }
    }
    Ok(())
}

#[cfg(all(test, unix))]
#[test]
fn clean_exit_before_shutdown_is_an_error() -> io::Result<()> {
    // Synchronize on the child's exit so the test needs no scheduling delay.
    let mut session = Spider::new("true").extract_session(Rule::Schema("unused"))?;
    let status = session.batch.worker.as_mut().unwrap().child.wait()?;
    assert!(status.success());
    assert_eq!(session.close().unwrap_err().kind(), ErrorKind::InvalidData);
    Ok(())
}
