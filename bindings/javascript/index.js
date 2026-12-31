import { execFile } from "node:child_process";

export class SpiderError extends Error {
  name = "SpiderError";
}

function encode(pages) {
  if (
    typeof pages === "string" ||
    typeof pages?.[Symbol.iterator] !== "function"
  ) {
    throw new TypeError("Pass an iterable of HTML strings to a batch method");
  }
  const frames = [];
  let bytes = 0;
  for (const page of pages) {
    if (typeof page !== "string")
      throw new TypeError("Expected an HTML string");
    const line = JSON.stringify(page);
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
  return args;
}

const object = (value) => value !== null && typeof value === "object" && !Array.isArray(value);

function checkRows(rows, ok) {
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
      if (state === "ok" || state === "recovered") {
        if (typeof value === "number") {
          if (!Number.isFinite(value) || (Number.isInteger(value) && !Number.isSafeInteger(value))) {
            throw new Error("Unsafe numeric value. Use a text field for large IDs.");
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

function decode(mode, raw) {
  const key = ["css", "xpath"].includes(mode) ? "values" : mode === "extract" ? "rows" : mode;
  const row = JSON.parse(raw);
  if (typeof row?.ok !== "boolean") throw new Error("Invalid status");
  if ("error" in row) {
    if (row.ok || key in row || typeof row.error !== "string" || !row.error) {
      throw new Error("Invalid error");
    }
    return { ok: false, error: row.error };
  }
  const value = row[key];
  if (mode === "extract") {
    checkRows(value, row.ok);
  } else if (mode === "article") {
    if (
      !Number.isSafeInteger(value?.blocks) ||
      value.blocks < 0 ||
      !["title", "author", "published", "canonical", "text"].every(
        (k) => typeof value[k] === "string",
      ) ||
      row.ok !== Boolean(value.text)
    )
      throw new Error("Invalid article");
  } else if (mode === "collection") {
    if (
      !Number.isSafeInteger(value?.blocks) ||
      value.blocks < 0 || value.blocks > 20_000 ||
      !["main", "document"].includes(value.region) ||
      typeof value.text !== "string" ||
      row.ok !== Boolean(value.text) ||
      (!row.ok && value.region !== "document")
    )
      throw new Error("Invalid collection");
    const parts = value.text ? value.text.split("\n\n", value.blocks + 1) : [];
    if (
      parts.length !== value.blocks ||
      parts.some((part) => !/[^ \t]/.test(part) || /[\r\n]/.test(part))
    )
      throw new Error("Invalid collection blocks");
  } else if (mode === "markdown") {
    if (typeof value !== "string" || row.ok !== Boolean(value))
      throw new Error("Invalid Markdown");
  } else if (
    !row.ok ||
    !Array.isArray(value) ||
    !value.every((item) => typeof item === "string")
  ) {
    throw new Error("Invalid list");
  }
  return { ok: row.ok, value };
}

function unwrap([page]) {
  if (page.error)
    throw new SpiderError(`Spider rejected the page (${page.error})`);
  return page.value;
}

export class Spider {
  constructor({
    binary = process.env.SPIDER_BIN ?? "spider",
    timeoutMs = 30000,
  } = {}) {
    if (typeof binary !== "string" || !binary || binary.includes("\0")) {
      throw new TypeError("Invalid Spider executable");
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
  }

  async #batch(mode, pages, arg) {
    const args = ["batch", mode];
    if (mode === "extract") args.push(...extractArgs(arg));
    if (mode === "collection" && arg !== undefined) {
      if (!object(arg) || Object.keys(arg).some((key) => key !== "filterControls")) {
        throw new TypeError("Expected collection options with filterControls");
      }
      const filter = Object.hasOwn(arg, "filterControls") ? arg.filterControls : undefined;
      if (filter !== undefined && typeof filter !== "boolean") {
        throw new TypeError("filterControls must be a boolean");
      }
      if (filter) args.push("--filter-controls");
    }
    if (["css", "xpath", "links"].includes(mode)) {
      if (typeof arg !== "string" || !arg.trim() || arg.includes("\0")) {
        throw new TypeError("Expected a nonempty selector or URL without NUL");
      }
      args.push(arg);
    }
    const frames = encode(pages);
    const { output, failed } = await new Promise((resolve, reject) => {
      const options = {
        timeout: this.timeoutMs,
        killSignal: "SIGKILL",
        windowsHide: true,
        encoding: "buffer",
        maxBuffer: 64 * 1024 ** 2,
      };
      let writeError;
      const child = execFile(
        this.binary,
        args,
        options,
        (error, stdout, stderr) => {
          if (error && error.code !== 1) {
            const reason =
              error.killed && error.signal === "SIGKILL"
                ? "timed out"
                : `failed (${error.code ?? error.signal}) ${stderr.subarray(0, 512).toString().trim()}`;
            reject(
              new SpiderError(`Spider batch ${mode} ${reason}`.trim(), {
                cause: error,
              }),
            );
          } else if (writeError) {
            reject(
              new SpiderError("Failed to send pages to Spider", {
                cause: writeError,
              }),
            );
          } else {
            resolve({ output: stdout, failed: Boolean(error) });
          }
        },
      );
      // Spider may reject the selector before it reads even the first page.
      child.stdin?.on("error", (error) => {
        writeError = error;
      });
      child.stdin?.end(frames.join(""));
    });
    let lines;
    try {
      lines = new TextDecoder("utf-8", { fatal: true })
        .decode(output)
        .split("\n");
    } catch (cause) {
      throw new SpiderError("Invalid UTF-8 from Spider", { cause });
    }
    if (lines.length !== frames.length + 1 || lines.pop() !== "") {
      throw new SpiderError(
        `Expected ${frames.length} newline-terminated replies`,
      );
    }
    const results = lines.map((line, i) => {
      try {
        return decode(mode, line);
      } catch (cause) {
        throw new SpiderError(`Invalid ${mode} reply for page ${i + 1}`, {
          cause,
        });
      }
    });
    if (failed !== results.some((row) => !row.ok)) {
      throw new SpiderError("Spider exit status disagrees with its replies");
    }
    return results;
  }

  extractMany(pages, options) {
    return this.#batch("extract", pages, options);
  }
  extract(html, options) {
    return this.extractMany([html], options).then(unwrap);
  }
  cssMany(pages, selector) {
    return this.#batch("css", pages, selector);
  }
  xpathMany(pages, expression) {
    return this.#batch("xpath", pages, expression);
  }
  linksMany(pages, baseUrl) {
    return this.#batch("links", pages, baseUrl);
  }
  articleMany(pages) {
    return this.#batch("article", pages);
  }
  collectionMany(pages, options) {
    return this.#batch("collection", pages, options);
  }
  markdownMany(pages) {
    return this.#batch("markdown", pages);
  }

  css(html, selector) {
    return this.cssMany([html], selector).then(unwrap);
  }
  xpath(html, expression) {
    return this.xpathMany([html], expression).then(unwrap);
  }
  links(html, baseUrl) {
    return this.linksMany([html], baseUrl).then(unwrap);
  }
  article(html) {
    return this.articleMany([html]).then(unwrap);
  }
  collection(html, options) {
    return this.collectionMany([html], options).then(unwrap);
  }
  markdown(html) {
    return this.markdownMany([html]).then(unwrap);
  }
}
