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

function decode(mode, raw) {
  const key = ["css", "xpath"].includes(mode) ? "values" : mode;
  const row = JSON.parse(raw);
  if (typeof row?.ok !== "boolean") throw new Error("Invalid status");
  if ("error" in row) {
    if (row.ok || key in row || typeof row.error !== "string" || !row.error) {
      throw new Error("Invalid error");
    }
    return { ok: false, error: row.error };
  }
  const value = row[key];
  if (mode === "article") {
    if (
      !Number.isSafeInteger(value?.blocks) ||
      value.blocks < 0 ||
      !["title", "author", "published", "canonical", "text"].every(
        (k) => typeof value[k] === "string",
      ) ||
      row.ok !== Boolean(value.text)
    )
      throw new Error("Invalid article");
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
  markdown(html) {
    return this.markdownMany([html]).then(unwrap);
  }
}
