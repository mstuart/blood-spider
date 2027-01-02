import { spawn } from "node:child_process";
import events from "node:events";
import { isIPv4 } from "node:net";
import { defaultBinary } from "./binary.js";

export class SpiderError extends Error {
  name = "SpiderError";
}

function archivePage(page) {
  if (!object(page) || Object.keys(page).length !== 2 ||
      !Object.hasOwn(page, "url") || !Object.hasOwn(page, "html")) {
    throw new TypeError("Expected an archive page with url and html");
  }
  const { url, html } = page;
  if (typeof url !== "string" || typeof html !== "string") {
    throw new TypeError("Expected url and html strings");
  }
  return { url, html };
}

function encode(pages, archive = false) {
  if (
    typeof pages === "string" ||
    typeof pages?.[Symbol.iterator] !== "function"
  ) {
    throw new TypeError("Pass an iterable of pages to a batch method");
  }
  const frames = [];
  let bytes = 0;
  for (const page of pages) {
    if (!archive && typeof page !== "string")
      throw new TypeError("Expected an HTML string");
    const line = JSON.stringify(archive ? archivePage(page) : page);
    const size = Buffer.byteLength(line);
    if (size > 4 * 1024 ** 2)
      throw new RangeError(`Encoded page ${frames.length + 1} exceeds 4 MiB`);
    bytes += size + 1;
    if (frames.length >= 1000 || bytes > 16 * 1024 ** 2) {
      throw new RangeError("Split batches larger than 1000 pages or 16 MiB");
    }
    frames.push(line + "\n");
  }
  return frames;
}

function extractArgs(options) {
  if (!options || typeof options !== "object" || Array.isArray(options) ||
      Object.keys(options).some((k) => !["schema", "baseline", "memory", "recoverAt"].includes(k))) {
    throw new TypeError("Expected extraction options");
  }
  const sources = ["schema", "baseline", "memory"].filter(
    (key) => Object.hasOwn(options, key) && options[key] !== undefined,
  );
  const path = options[sources[0]];
  if (sources.length !== 1 || typeof path !== "string" || !path || path.includes("\0")) {
    throw new TypeError("Provide exactly one schema, baseline or memory path");
  }
  const args = [`--${sources[0]}`, path];
  const recoverAt = Object.hasOwn(options, "recoverAt") ? options.recoverAt : undefined;
  if (recoverAt !== undefined) {
    if (sources[0] === "schema" || !Number.isInteger(recoverAt) || recoverAt < 75 || recoverAt > 100) {
      throw new RangeError("Recovery needs a baseline or memory and an integer from 75 to 100");
    }
    args.push("--recover-at", String(recoverAt));
  }
  return { args, recovery: recoverAt !== undefined };
}

const object = (value) => value !== null && typeof value === "object" && !Array.isArray(value);

function booleanArgs(options, flags) {
  if (options === undefined) return [];
  if (!object(options) || Object.keys(options).some(key => !Object.hasOwn(flags, key))) {
    throw new TypeError(`Expected options with ${Object.keys(flags).join(" or ")}`);
  }
  const args = [];
  for (const [name, flag] of Object.entries(flags)) {
    const value = Object.hasOwn(options, name) ? options[name] : undefined;
    if (value !== undefined && typeof value !== "boolean") {
      throw new TypeError(`${name} must be a boolean`);
    }
    if (value) args.push(flag);
  }
  return args;
}

const readerFlags = {
  article: { largeFile: "--large-file" },
  collection: { filterControls: "--filter-controls", largeFile: "--large-file" },
  markdown: { main: "--main", focus: "--focus", largeFile: "--large-file" },
  prose: { markdown: "--markdown", largeFile: "--large-file" },
};

function readerArgs(mode, options) {
  const args = booleanArgs(options, readerFlags[mode]);
  if (mode === "markdown" && args.includes("--main") && args.includes("--focus")) {
    throw new RangeError("main and focus are mutually exclusive");
  }
  return args;
}

function replyKey(mode, args) {
  if (mode === "prose") return args.includes("--markdown") ? "markdown" : "text";
  if (mode === "css" || mode === "xpath") return "values";
  return mode === "extract" ? "rows" : mode;
}

function jsonldArgs(options) {
  if (options === undefined) return [];
  if (!object(options) || Object.keys(options).some(key => key !== "type")) {
    throw new TypeError("Expected JSON-LD options with type");
  }
  if (!Object.hasOwn(options, "type")) return [];
  const name = options.type;
  if (typeof name !== "string" || !name || name.trim() !== name || name.startsWith("--") ||
      name.includes("\0") || !name.isWellFormed() || Buffer.byteLength(name) > 8192) {
    throw new TypeError("Invalid JSON-LD type");
  }
  return ["--type", name];
}

const issueReasons = new Set(["empty", "external", "invalid_json", "duplicate_key", "invalid_node", "invalid_type"]);

function checkJsonLd(report, ok) {
  if (!object(report) || Object.keys(report).length !== 3) throw new Error("Invalid JSON-LD report");
  const { scripts, items, issues } = report;
  if (!Number.isInteger(scripts) || scripts < 0 || scripts > 256 ||
      !Array.isArray(items) || items.length > 10000 || !Array.isArray(issues) ||
      issues.length > scripts || ok !== (items.length > 0 && !issues.length)) {
    throw new Error("Inconsistent JSON-LD counts or status");
  }
  const rejected = new Set();
  let previous = 0;
  for (const issue of issues) {
    if (!object(issue) || Object.keys(issue).length !== 2 || !Number.isInteger(issue.script) ||
        issue.script <= previous || issue.script > scripts || !issueReasons.has(issue.reason)) {
      throw new Error("Invalid JSON-LD issue");
    }
    previous = issue.script;
    rejected.add(issue.script);
  }
  previous = 0;
  const pointers = new Set();
  for (const item of items) {
    if (!object(item) || Object.keys(item).length !== 3) throw new Error("Invalid JSON-LD item");
    const { script, pointer, value } = item;
    if (!Number.isInteger(script) || script < 1 || script > scripts || script < previous ||
        rejected.has(script) || !object(value) || typeof pointer !== "string" ||
        !pointer.isWellFormed() || Buffer.byteLength(pointer) > 4096 ||
        (pointer && !pointer.startsWith("/")) || /~(?![01])/.test(pointer)) {
      throw new Error("Invalid JSON-LD match");
    }
    if (script !== previous) pointers.clear();
    if (pointers.has(pointer)) throw new Error("Duplicate JSON-LD match");
    pointers.add(pointer);
    previous = script;
  }
}

function checkRows(rows, ok, recovery, preserveLine) {
  if (!Array.isArray(rows) || !rows.length) throw new Error("Expected rows");
  const keys = new Set();
  for (const row of rows) {
    const { key, data, status } = row;
    if (typeof key !== "string" || !key || !object(status) || !object(data) ||
        !Object.keys(status).length || Object.keys(status).length !== Object.keys(data).length) {
      throw new Error("Invalid row");
    }
    if (keys.has(key) || Object.keys(data).length !== Object.keys(rows[0].data).length ||
        Object.keys(data).some((field) => !Object.hasOwn(rows[0].data, field))) {
      throw new Error("Inconsistent record identity");
    }
    keys.add(key);
    let valid = true;
    for (const [field, state] of Object.entries(status)) {
      if (!field || typeof state !== "string" || !state || !Object.hasOwn(data, field)) {
        throw new Error("Invalid field status");
      }
      const value = data[field];
      if (state === "recovered" && !recovery) {
        throw new Error("Unexpected recovery without a threshold");
      }
      if (state === "ok" || state === "recovered") {
        if (typeof value === "number") {
          if (!preserveLine && (!Number.isFinite(value) || (Number.isInteger(value) && !Number.isSafeInteger(value)))) {
            throw new Error("Unsafe numeric value. Use extractLines to retain the original digits.");
          }
        } else if (!["string", "boolean"].includes(typeof value)) {
          throw new Error("Expected a scalar");
        }
      } else if (value !== null) {
        throw new Error("Unverified value");
      } else if (state !== "absent") valid = false;
    }
    if (row.ok !== valid) throw new Error("Inconsistent row status");
  }
  if (ok !== rows.every((row) => row.ok)) throw new Error("Inconsistent page status");
}

function checkMembers(raw, row, checkNumbers, integersOnly = false) {
  // In valid JSON each colon outside a string introduces one object member.
  // JSON.parse resolves escapes and folds duplicate names. A smaller count
  // after parsing means a value was overwritten somewhere in the reply.
  let members = 0;
  let quoted = false;
  for (let i = 0; i < raw.length; i++) {
    if (raw[i] === "\\") i++;
    else if (raw[i] === '"') quoted = !quoted;
    else if (!quoted && raw[i] === ":") members++;
    else if (integersOnly && !quoted && ".eE".includes(raw[i])) {
      // JSON.parse can round a fractional status or depth to an integer.
      throw new Error("Expected integer tokens");
    }
  }
  const pending = [row];
  while (pending.length) {
    const node = pending.pop();
    const array = Array.isArray(node);
    const children = array ? node : Object.values(node);
    if (!array) members -= children.length;
    for (const child of children) {
      if (child !== null && typeof child === "object") pending.push(child);
      if (checkNumbers && typeof child === "number" &&
          (!Number.isFinite(child) || (Number.isInteger(child) && !Number.isSafeInteger(child)))) {
        throw new Error("Unsafe JSON-LD number. Use the CLI to retain the original digits.");
      }
    }
  }
  if (members !== 0) throw new Error("Duplicate JSON member");
}

// Batch envelopes and live crawls carry the same reader payloads. Live
// crawls omit empty documents, so every emitted record must have text.
function checkReader(mode, value, ok) {
  const strings = mode === "article"
    ? ["title", "author", "published", "canonical", "text"]
    : ["region", "text"];
  if (!object(value) || Object.keys(value).length !== strings.length + 1 ||
      !strings.every(k => Object.hasOwn(value, k) && typeof value[k] === "string" && value[k].isWellFormed()) ||
      !Object.hasOwn(value, "blocks") || !Number.isSafeInteger(value.blocks) ||
      value.blocks < 0 || value.blocks > 20_000 || ok !== Boolean(value.text)) {
    throw new Error(`Invalid ${mode}`);
  }
  if (mode === "collection" && value.region !== "document" && (!ok || value.region !== "main")) {
    throw new Error("Invalid collection region");
  }
  const parts = value.text ? value.text.split("\n\n", value.blocks + 1) : [];
  if (parts.length !== value.blocks || parts.some(part => !/[^ \t]/.test(part) || /[\r\n]/.test(part))) {
    throw new Error(`Invalid ${mode} blocks`);
  }
}

function decode(mode, key, raw, recovery, preserveLine) {
  const row = JSON.parse(raw);
  if (typeof row?.ok !== "boolean") throw new Error("Invalid status");
  // The lines API returns the original text, never these parsed numbers.
  checkMembers(raw, row, mode === "jsonld" && !preserveLine);
  if ((mode === "jsonld" || mode === "prose") && Object.keys(row).length !== 2) {
    throw new Error(`Invalid ${mode} envelope`);
  }
  if ("error" in row) {
    if (row.ok || key in row || typeof row.error !== "string" || !row.error) {
      throw new Error("Invalid error");
    }
    return { ok: false, error: row.error };
  }
  const value = row[key];
  if (mode === "extract") {
    checkRows(value, row.ok, recovery, preserveLine);
  } else if (mode === "jsonld") {
    checkJsonLd(value, row.ok);
  } else if (mode === "article" || mode === "collection") {
    checkReader(mode, value, row.ok);
  } else if (mode === "markdown" || mode === "prose") {
    if (typeof value !== "string" || !value.isWellFormed() || row.ok !== Boolean(value))
      throw new Error(`Invalid ${key}`);
  } else if (
    !row.ok ||
    !Array.isArray(value) ||
    !value.every((item) => typeof item === "string")
  ) {
    throw new Error("Invalid list");
  }
  return { ok: row.ok, value };
}

function replies(mode, key, output, count, recovery, preserveLines = false) {
  let lines;
  try {
    lines = new TextDecoder("utf-8", { fatal: true })
      .decode(output)
      // Count one extra field to reject trailing data without allocating
      // one array slot per newline in a malformed response.
      .split("\n", count + 2);
  } catch (cause) {
    throw new SpiderError("Invalid UTF-8 from Spider", { cause });
  }
  if (lines.length !== count + 1 || lines.pop() !== "") {
    throw new SpiderError(
      `Expected ${count} newline-terminated replies`,
    );
  }
  return lines.map((line, i) => {
    try {
      const page = decode(mode, key, line, recovery, preserveLines);
      return preserveLines ? { ok: page.ok, line } : page;
    } catch (cause) {
      throw new SpiderError(`Invalid ${mode} reply for page ${i + 1}`, {
        cause,
      });
    }
  });
}

function unwrap([page]) {
  if (page.error) {
    const error = new SpiderError(`Spider rejected the page (${page.error})`);
    error.pageError = page.error;
    throw error;
  }
  return page.value;
}

const maxBuffer = 64 * 1024 ** 2;
const detached = process.platform !== "win32";

function spawnSpider(binary, args, onError, stdin = "pipe") {
  let child;
  try {
    child = spawn(binary, args, { windowsHide: true, detached, stdio: [stdin, "pipe", "pipe"] });
  } catch (cause) {
    return { failed: Promise.resolve(cause).then(onError) };
  }
  child.on("error", onError);
  // EMFILE and ENFILE can leave all pipes unset. Wait for Node's error
  // before reporting the failure, even if the first request starts now.
  if (!child.stdout || !child.stderr || (stdin === "pipe" && !child.stdin)) {
    return { failed: events.once(child, "error") };
  }
  return { child };
}

function stopSpider(child) {
  if (!child) return;
  // A wrapper can exit long before its inherited pipes close. Once Node
  // has reaped it, the PID is no longer ours to use as a process group ID.
  if (child.pid > 1 && child.exitCode === null && child.signalCode === null) {
    if (detached) {
      try { process.kill(-child.pid, "SIGKILL"); }
      catch { child.kill("SIGKILL"); }
    } else child.kill("SIGKILL");
  }
  for (const stream of child.stdio ?? []) stream?.destroy();
}

// execFile cannot start a private process group. Drain both pipes while
// writing the request, and keep the deadline active until both reach EOF.
function runBatch(binary, args, frames, timeout) {
  return new Promise((resolve, reject) => {
    const prefix = `Spider batch ${args[1]}`;
    const chunks = [];
    let bytes = 0;
    let stderr = Buffer.alloc(0);
    let stderrBytes = 0;
    let writeError, stopped = false;
    const timer = setTimeout(() => stop(new SpiderError(`${prefix} timed out`)), timeout);
    function stop(error) {
      if (stopped) return;
      stopped = true;
      clearTimeout(timer);
      reject(error);
      stopSpider(child);
    }
    function fail(cause) {
      const reason = `failed (${cause.code ?? cause.signal}) ${stderr.toString().trim()}`;
      stop(new SpiderError(`${prefix} ${reason}`.trim(), { cause }));
    }
    function overflow(stream) {
      const cause = new RangeError(`${stream} maxBuffer length exceeded`);
      cause.code = "ERR_CHILD_PROCESS_STDIO_MAXBUFFER";
      fail(cause);
    }
    const { child } = spawnSpider(binary, args, fail);
    if (!child) return;
    child.stdout.on("data", chunk => {
      bytes += chunk.length;
      if (bytes > maxBuffer) return overflow("stdout");
      chunks.push(chunk);
    });
    child.stderr.on("data", chunk => {
      stderrBytes += chunk.length;
      if (stderrBytes > maxBuffer) return overflow("stderr");
      if (stderr.length < 512) {
        stderr = Buffer.concat([stderr, chunk.subarray(0, 512 - stderr.length)]);
      }
    });
    child.stdout.on("error", fail);
    child.stderr.on("error", fail);
    child.once("close", (code, signal) => {
      clearTimeout(timer);
      if (stopped) return;
      if (code !== 0 && code !== 1) {
        const cmd = [binary, ...args].join(" ");
        fail(Object.assign(new Error(`Command failed: ${cmd}\n${stderr}`), {
          cmd, code, signal, killed: child.killed,
        }));
      } else if (writeError) {
        reject(new SpiderError("Failed to send pages to Spider", { cause: writeError }));
      } else {
        resolve({ output: Buffer.concat(chunks, bytes), failed: code === 1 });
      }
    });
    // Spider may reject the selector before it reads even the first page.
    child.stdin.on("error", error => { writeError = error; });
    child.stdin.end(frames.join(""));
  });
}

export class Spider {
  #httpsPool;

  constructor(options = {}) {
    const { binary = process.env.SPIDER_BIN ?? defaultBinary(), timeoutMs = 30000 } = options;
    const httpsPool = Object.hasOwn(options, "httpsPool") ? options.httpsPool : undefined;
    if (typeof binary !== "string" || !binary || binary.includes("\0")) {
      throw new TypeError("Invalid Spider executable");
    }
    if (httpsPool !== undefined && (typeof httpsPool !== "string" || !httpsPool.trim() ||
        httpsPool.trimStart().startsWith("--") || httpsPool.includes("://") ||
        httpsPool.includes("\0") || !httpsPool.isWellFormed())) {
      throw new TypeError("Invalid httpsPool executable path");
    }
    if (
      !Number.isInteger(timeoutMs) ||
      timeoutMs < 1 ||
      timeoutMs > 2147483647
    ) {
      throw new RangeError(
        "Expected a timeout between 1 and 2147483647 milliseconds",
      );
    }
    this.binary = binary;
    this.timeoutMs = timeoutMs;
    this.#httpsPool = httpsPool;
  }

  async #batch(mode, pages, arg, options, preserveLines = false) {
    const args = ["batch", mode];
    const rule = mode === "extract" ? extractArgs(arg) : undefined;
    if (rule) args.push(...rule.args);
    if (mode === "jsonld") args.push(...jsonldArgs(options));
    if (Object.hasOwn(readerFlags, mode)) args.push(...readerArgs(mode, options));
    const archive = mode === "links" && options?.archive === true;
    if (["css", "xpath", "links"].includes(mode) && !archive) {
      if (typeof arg !== "string" || !arg.trim() || arg.includes("\0")) {
        throw new TypeError("Expected a nonempty selector or URL without NUL");
      }
      args.push(arg);
      if (mode !== "links") {
        const flags = booleanArgs(options, { repairHtml: "--repair-html" });
        if (flags.length && arg.startsWith("--")) throw new TypeError("A repair selector cannot start with --");
        args.push(...flags);
      }
    }
    const frames = encode(pages, archive);
    const { output, failed } = await runBatch(this.binary, args, frames, this.timeoutMs);
    const results = replies(mode, replyKey(mode, args), output, frames.length, rule?.recovery, preserveLines);
    if (failed !== results.some((row) => !row.ok)) {
      throw new SpiderError("Spider exit status disagrees with its replies");
    }
    return preserveLines ? results.map(page => page.line) : results;
  }

  crawlPages(url, options) {
    return new CrawlStream(this.binary, this.timeoutMs, url, options, this.#httpsPool);
  }

  crawlArticles(url, options) {
    return new CrawlStream(this.binary, this.timeoutMs, url, options, this.#httpsPool, "article");
  }

  crawlCollections(url, options) {
    return new CrawlStream(this.binary, this.timeoutMs, url, options, this.#httpsPool, "collection");
  }

  extractSession(options) {
    return new ExtractSession(this.binary, this.timeoutMs, "extract", extractArgs(options));
  }

  extractLines(pages, options) {
    return this.#batch("extract", pages, options, undefined, true);
  }
  extractMany(pages, options) {
    return this.#batch("extract", pages, options);
  }
  extract(html, options) {
    return this.extractMany([html], options).then(unwrap);
  }
  cssMany(pages, selector, options) {
    return this.#batch("css", pages, selector, options);
  }
  xpathMany(pages, expression, options) {
    return this.#batch("xpath", pages, expression, options);
  }
  linksMany(pages, baseUrl) {
    return this.#batch("links", pages, baseUrl);
  }
  archiveSession() {
    return new ArchiveSession(this.binary, this.timeoutMs, "links");
  }
  archiveLinks(pages) {
    return this.#batch("links", pages, undefined, { archive: true });
  }
  jsonldSession(options) {
    return new JsonLdSession(this.binary, this.timeoutMs, "jsonld", { args: jsonldArgs(options) });
  }
  jsonldLines(pages, options) {
    return this.#batch("jsonld", pages, undefined, options, true);
  }
  jsonldMany(pages, options) {
    return this.#batch("jsonld", pages, undefined, options);
  }
  jsonld(html, options) {
    return this.jsonldMany([html], options).then(unwrap);
  }
  articleMany(pages, options) {
    return this.#batch("article", pages, undefined, options);
  }
  proseMany(pages, options) {
    return this.#batch("prose", pages, undefined, options);
  }
  proseSession(options) {
    const args = readerArgs("prose", options);
    return new ProseSession(this.binary, this.timeoutMs, "prose", { args });
  }
  collectionMany(pages, options) {
    return this.#batch("collection", pages, undefined, options);
  }
  markdownSession(options) {
    const args = readerArgs("markdown", options);
    return new MarkdownSession(this.binary, this.timeoutMs, "markdown", { args });
  }
  markdownMany(pages, options) {
    return this.#batch("markdown", pages, undefined, options);
  }

  css(html, selector, options) {
    return this.cssMany([html], selector, options).then(unwrap);
  }
  xpath(html, expression, options) {
    return this.xpathMany([html], expression, options).then(unwrap);
  }
  links(html, baseUrl) {
    return this.linksMany([html], baseUrl).then(unwrap);
  }
  article(html, options) {
    return this.articleMany([html], options).then(unwrap);
  }
  prose(html, options) {
    return this.proseMany([html], options).then(unwrap);
  }
  collection(html, options) {
    return this.collectionMany([html], options).then(unwrap);
  }
  markdown(html, options) {
    return this.markdownMany([html], options).then(unwrap);
  }
}

const maxHtml = 2 * 1024 ** 2;
// JSON can expand each byte to a six-byte Unicode escape.
const maxFrame = 6 * (maxHtml + 8192) + 1024;

function crawlOrigin(url) {
  if (typeof url !== "string" || !url.isWellFormed() || Buffer.byteLength(url) > 8192 ||
      /[\x00-\x20\x7f\\]/.test(url)) throw new TypeError("Invalid crawl URL");
  const authority = /^https?:\/\/([^/?#]+)/i.exec(url)?.[1];
  if (!authority || authority.includes("@") || authority.endsWith(":")) {
    throw new TypeError("Expected an HTTP(S) URL without credentials");
  }
  const parsed = new URL(url);
  if (isIPv4(parsed.hostname) && authority.split(":", 1)[0] !== parsed.hostname) {
    throw new TypeError("Expected a dotted-decimal IPv4 address without leading zeros");
  }
  if (parsed.port === "0") throw new TypeError("Invalid crawl port");
  return parsed.origin;
}

function scheduleArgs({ jobs, delayMs, retries, requestTimeoutMs, window, rolling, rollingPerWorker }, secure, httpsPool) {
  const args = [];
  if (secure && httpsPool !== undefined) args.push("--https-pool", httpsPool);
  for (const [name, flag, value, min, max] of [
    ["jobs", "--jobs", jobs, 1, 16],
    ["delayMs", "--delay-ms", delayMs, 0, 60000],
    ["retries", "--retries", retries, 0, 5],
    ["requestTimeoutMs", "--timeout-ms", requestTimeoutMs, 1, 120000],
    ["window", "--window", window, jobs ?? 2, secure ? 64 : 16],
  ]) {
    if (value === undefined) continue;
    if (!Number.isInteger(value) || value < min || value > max) {
      throw new RangeError(`${name} must be an integer from ${min} to ${max}`);
    }
    args.push(flag, String(value));
  }
  if (window !== undefined) {
    if (delayMs !== 0 || retries !== 0) throw new TypeError("window requires delayMs and retries set to 0");
    if (secure && !httpsPool) throw new TypeError("An HTTPS window requires httpsPool on Spider");
  }
  const modes = booleanArgs({ rolling, rollingPerWorker }, {
    rolling: "--rolling", rollingPerWorker: "--rolling-per-worker",
  });
  if (modes.length > 1) throw new TypeError("Choose either rolling or rollingPerWorker");
  if (modes.length && window === undefined) throw new TypeError("Rolling crawls require a window");
  if (secure && rollingPerWorker) throw new TypeError("rollingPerWorker requires HTTP");
  return args.concat(modes);
}

// Pull from stdout only on demand. readline can buffer arbitrarily many lines
// or grow an unterminated line without checking its size.
async function* crawlFrames(stdout) {
  let frame = Buffer.allocUnsafe(65536);
  let size = 0;
  for await (const chunk of stdout) {
    let start = 0;
    while (start < chunk.length) {
      const lf = chunk.indexOf(10, start);
      const end = lf < 0 ? chunk.length : lf;
      const length = size + end - start;
      if (length >= maxFrame) throw new SpiderError("Spider crawl frame exceeds the size limit");
      if (length > frame.length) {
        const larger = Buffer.allocUnsafe(Math.min(maxFrame, Math.max(length, 2 * frame.length)));
        frame.copy(larger, 0, 0, size);
        frame = larger;
      }
      chunk.copy(frame, size, start, end);
      size = length;
      if (lf >= 0) {
        yield frame.subarray(0, size);
        size = 0;
      }
      start = end + 1;
    }
  }
  if (size) throw new SpiderError("Unterminated crawl frame");
}

class CrawlStream {
  #reader;
  #origin;
  #depth;
  #limit;
  #lastDepth = -1;
  #seen = new Set();
  #timeout;
  #child;
  #frames;
  #done;
  #busy = false;
  #closed = false;
  #failure;
  #removeAbort;

  constructor(binary, timeout, url, options = {}, httpsPool, reader) {
    this.#reader = reader;
    this.#origin = crawlOrigin(url);
    const keys = ["follow", "depth", "limit", "signal", "jobs", "delayMs", "retries",
      "requestTimeoutMs", "window", "rolling", "rollingPerWorker"];
    if (reader === "collection") keys.push("filterControls");
    if (!object(options) || Object.keys(options).some(key => !keys.includes(key))) {
      throw new TypeError(`Expected crawl options from ${keys.join(", ")}`);
    }
    const settings = { __proto__: null, ...options };
    const { depth = 2, limit = 50, follow, signal } = settings;
    if (signal !== undefined && !(signal instanceof AbortSignal)) {
      throw new TypeError("Expected an AbortSignal");
    }
    if (!Number.isInteger(depth) || depth < 0 || depth > 32) {
      throw new RangeError("depth must be an integer from 0 to 32");
    }
    if (!Number.isInteger(limit) || limit < 1 || limit > 1000) {
      throw new RangeError("limit must be an integer from 1 to 1000");
    }
    const args = ["crawl", url, "--stream", "--depth", String(depth), "--limit", String(limit)];
    if (follow !== undefined) {
      if (typeof follow !== "string" || !follow.trim() || follow.trimStart().startsWith("--") ||
          follow.includes("\0") || !follow.isWellFormed() || Buffer.byteLength(follow) > 512) {
        throw new TypeError("Invalid follow selector");
      }
      args.push("--follow", follow);
    }
    args.push(...scheduleArgs(settings, this.#origin.startsWith("https://"), httpsPool));
    if (reader) args.push(`--${reader}s`);
    if (reader === "collection") {
      args.push(...booleanArgs({ filterControls: settings.filterControls }, { filterControls: "--filter-controls" }));
    }
    this.#depth = depth;
    this.#limit = depth === 0 ? 1 : limit;
    this.#timeout = timeout;
    if (signal?.aborted) {
      this.#closed = true;
      this.#done = Promise.resolve();
      return;
    }
    if (signal) {
      // End a pending next() like close(). Rejecting it as well would
      // obscure pipeline's own cancellation error with an AggregateError.
      const abort = () => this.#stop();
      if (events.addAbortListener) {
        const listener = events.addAbortListener(signal, abort);
        this.#removeAbort = () => listener[Symbol.dispose]();
      } else {
        // Node 20 before 20.5.
        signal.addEventListener("abort", abort, { once: true });
        this.#removeAbort = () => signal.removeEventListener("abort", abort);
      }
    }
    const { child, failed } = spawnSpider(binary, args, cause =>
      this.#stop(new SpiderError(`Spider crawl failed (${cause.code})`, { cause })), "ignore");
    if (!child) {
      this.#done = failed;
      return;
    }
    this.#child = child;
    // Prevent Node from draining unread output if the CLI exits before the first next().
    child.stdout.on("readable", () => {});
    this.#frames = crawlFrames(child.stdout);
    let stderr = Buffer.alloc(0);
    let bytes = 0;
    child.stderr.on("data", chunk => {
      bytes += chunk.length;
      if (bytes > 1024 ** 2) this.#stop(new SpiderError("Spider crawl stderr exceeded 1 MiB"));
      if (stderr.length < 512) {
        stderr = Buffer.concat([stderr, chunk.subarray(0, 512 - stderr.length)]);
      }
    });
    for (const stream of [child.stdout, child.stderr]) {
      stream.on("error", cause => this.#stop(new SpiderError("Failed to read from Spider", { cause })));
    }
    this.#done = new Promise(resolve => {
      child.once("close", (code, signal) => {
        resolve({ code, signal, detail: stderr.toString().trim() });
      });
    });
  }

  #remember(url) {
    if (crawlOrigin(url) !== this.#origin || url.includes("#") ||
        this.#seen.has(url) || this.#seen.size >= this.#limit) {
      throw new Error("Invalid crawl source");
    }
    // Avoid retaining the full frame through a sliced URL string.
    this.#seen.add(Buffer.from(url).toString());
  }

  #page(frame) {
    const raw = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(frame);
    const page = JSON.parse(raw);
    if (this.#reader) {
      // The seed and whole levels can be absent. Only the final source
      // URL identifies a document. Publisher metadata can refer elsewhere.
      if (!object(page) || Object.keys(page).length !== 2 ||
          !Object.hasOwn(page, "source") || !Object.hasOwn(page, this.#reader)) {
        throw new Error("Unexpected crawl fields");
      }
      checkReader(this.#reader, page[this.#reader], true);
      checkMembers(raw, page, false, true);
      this.#remember(page.source);
      return page;
    }
    if (!object(page) || Object.keys(page).length !== 4 ||
        !["url", "html", "depth", "status"].every(key => Object.hasOwn(page, key))) {
      throw new Error("Unexpected crawl fields");
    }
    const { url, html, status, depth } = page;
    if (typeof html !== "string" || !html.isWellFormed() ||
        Buffer.byteLength(html) > maxHtml || !Number.isInteger(status) ||
        status < 200 || status >= 300 || status === 206 ||
        !Number.isInteger(depth) || depth < 0 || depth > this.#depth ||
        (depth === 0 && this.#seen.size) || depth < this.#lastDepth || depth > this.#lastDepth + 1) {
      throw new Error("Invalid crawl page");
    }
    checkMembers(raw, page, false, true);
    this.#remember(url);
    this.#lastDepth = depth;
    return page;
  }

  #stop(error) {
    if (this.#closed) return;
    this.#closed = true;
    this.#removeAbort?.();
    this.#removeAbort = undefined;
    this.#failure = error;
    this.#frames = undefined;
    this.#seen.clear();
    stopSpider(this.#child);
  }

  async close() {
    this.#stop();
    await this.#done;
  }

  [Symbol.asyncIterator]() { return this; }

  async return() {
    await this.close();
    return { done: true, value: undefined };
  }

  async next() {
    if (this.#busy) throw new SpiderError("Spider crawl is busy");
    this.#busy = true;
    const timer = setTimeout(() => this.#stop(new SpiderError("Spider crawl timed out")), this.#timeout);
    try {
      if (!this.#child) await this.#done;
      if (!this.#closed) {
        const frame = await this.#frames.next();
        if (!this.#closed && !frame.done) return { done: false, value: this.#page(frame.value) };
        const { code, signal, detail } = await this.#done;
        if (!this.#closed && code !== 0) {
          throw new SpiderError(`Spider crawl exited with ${code ?? signal} ${detail}`.trim());
        }
        if (!this.#closed && !this.#seen.size) {
          throw new SpiderError(`Spider crawl returned no ${this.#reader ?? "seed page"}`);
        }
        this.#stop();
      }
    } catch (cause) {
      this.#stop(cause instanceof SpiderError ? cause :
        new SpiderError(`Invalid crawl page ${this.#seen.size + 1}`, { cause }));
    } finally {
      clearTimeout(timer);
      if (this.#closed) await this.#done;
      this.#busy = false;
    }
    if (this.#failure) {
      const error = this.#failure;
      this.#failure = undefined;
      throw error;
    }
    return { done: true, value: undefined };
  }
}

// The CLI flushes replies per read, but the cumulative exit status arrives
// only at EOF. Keep one set of listeners, even for long-lived sessions.
class BatchSession {
  #mode;
  #key;
  #child;
  #recovery;
  #timeout;
  #done;
  #pending;
  #busy = false;
  #closing;
  #failedPage = false;
  #failure;
  #reported = false;

  constructor(binary, timeout, mode, { args = [], recovery } = {}) {
    this.#mode = mode;
    this.#key = replyKey(mode, args);
    this.#timeout = timeout;
    this.#recovery = recovery;
    const { child, failed } = spawnSpider(binary, ["batch", mode, ...args], cause =>
      this.#fail(`Spider batch ${mode} failed (${cause.code})`, cause));
    if (!child) {
      this.#done = failed;
      return;
    }
    this.#child = child;
    let stderr = Buffer.alloc(0);
    let bytes = 0;
    child.stderr.on("data", (chunk) => {
      bytes += chunk.length;
      if (bytes > maxBuffer) this.#fail("Spider stderr exceeded 64 MiB");
      if (stderr.length < 512) {
        stderr = Buffer.concat([stderr, chunk.subarray(0, 512 - stderr.length)]);
      }
    });
    child.stdout.on("data", (chunk) => this.#receive(chunk));
    child.stdin.on("error", (cause) => this.#fail("Failed to send pages to Spider", cause));
    for (const stream of [child.stdout, child.stderr]) {
      stream.on("error", (cause) => this.#fail("Failed to read from Spider", cause));
    }
    this.#done = new Promise((resolve) => {
      child.once("close", (code, signal) => {
        if (!this.#closing || (code !== 0 && code !== 1)) {
          this.#fail(`Spider batch ${mode} exited unexpectedly (${code ?? signal}) ${stderr.toString().trim()}`.trim());
        } else if (Boolean(code) !== this.#failedPage) {
          this.#fail("Spider exit status disagrees with its replies");
        }
        resolve();
      });
    });
  }

  #fail(message, cause) {
    if (this.#failure) return;
    this.#failure = new SpiderError(message, { cause });
    stopSpider(this.#child);
    this.#pending?.reject(this.#failure);
  }

  #deadline() {
    return setTimeout(() => this.#fail(`Spider batch ${this.#mode} timed out`), this.#timeout);
  }

  #receive(chunk) {
    const request = this.#pending;
    if (!request || !request.remaining) return this.#fail("Unexpected Spider reply outside a batch");
    request.bytes += chunk.length;
    if (request.bytes > maxBuffer) return this.#fail("Spider stdout exceeded 64 MiB");
    request.chunks.push(chunk);
    // Count LF bytes without decoding a split UTF-8 character or repeatedly
    // copying a large incomplete response.
    for (let i = chunk.indexOf(10); i >= 0; i = chunk.indexOf(10, i + 1)) {
      if (--request.remaining === 0) {
        if (i !== chunk.length - 1) return this.#fail("Unexpected extra Spider output");
        if (request.sent) request.resolve();
      }
    }
  }

  async exchange(pages, preserveLines = false) {
    if (this.#busy) throw new SpiderError("Spider session is busy");
    if (this.#closing || this.#reported) throw new SpiderError("Spider session is closed");
    this.#busy = true;
    let timer;
    try {
      if (!this.#child) await this.#done;
      if (this.#failure) {
        this.#reported = true;
        throw this.#failure;
      }
      const frames = encode(pages, this.#mode === "links");
      if (!frames.length) return [];
      timer = this.#deadline();
      await new Promise((resolve, reject) => {
        const request = this.#pending = {
          resolve, reject, sent: false, remaining: frames.length, bytes: 0, chunks: [],
        };
        this.#child.stdin.write(frames.join(""), (error) => {
          if (error) return this.#fail("Failed to send pages to Spider", error);
          request.sent = true;
          if (!request.remaining) resolve();
        });
      });
      if (this.#failure) throw this.#failure;
      const { chunks, bytes } = this.#pending;
      const results = replies(
        this.#mode, this.#key, Buffer.concat(chunks, bytes), frames.length, this.#recovery, preserveLines,
      );
      this.#failedPage ||= results.some((page) => !page.ok);
      return preserveLines ? results.map(page => page.line) : results;
    } catch (cause) {
      if (!this.#pending) throw cause; // Invalid input never reached Spider.
      this.#fail(cause.message, cause);
      this.#reported = true;
      throw this.#failure;
    } finally {
      clearTimeout(timer);
      this.#pending = undefined;
      this.#busy = false;
    }
  }

  close() {
    if (this.#busy) return Promise.reject(new SpiderError("Spider session is busy"));
    return this.#closing ??= this.#finish();
  }

  async #finish() {
    const timer = this.#deadline();
    try {
      if (!this.#failure) this.#child?.stdin.end();
      await this.#done;
      if (this.#failure && !this.#reported) throw this.#failure;
    } finally {
      clearTimeout(timer);
    }
  }
}

class ExtractSession extends BatchSession {
  extractLines(pages) {
    return this.exchange(pages, true);
  }
  extractMany(pages) {
    return this.exchange(pages);
  }
  extract(html) {
    return this.extractMany([html]).then(unwrap);
  }
}

class JsonLdSession extends BatchSession {
  jsonldLines(pages) {
    return this.exchange(pages, true);
  }
  jsonldMany(pages) {
    return this.exchange(pages);
  }
  jsonld(html) {
    return this.jsonldMany([html]).then(unwrap);
  }
}

class ProseSession extends BatchSession {
  proseMany(pages) {
    return this.exchange(pages);
  }
  prose(html) {
    return this.proseMany([html]).then(unwrap);
  }
}

class MarkdownSession extends BatchSession {
  markdownMany(pages) {
    return this.exchange(pages);
  }
  markdown(html) {
    return this.markdownMany([html]).then(unwrap);
  }
}

class ArchiveSession extends BatchSession {
  archiveLinks(pages) {
    return this.exchange(pages);
  }
  links(html, baseUrl) {
    return this.archiveLinks([{ url: baseUrl, html }]).then(unwrap);
  }
}
