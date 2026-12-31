"use strict";

const { execFile } = require("node:child_process");
const { createHash } = require("node:crypto");
const { mkdtemp, readFile, rm, writeFile } = require("node:fs/promises");
const { tmpdir } = require("node:os");
const { isAbsolute, join } = require("node:path");

// Hash of Spider's complete static inspector template with the inert data
// block emptied. Review changes to src/inspect_assets.blood before updating.
const TEMPLATE =
  "af2c70bb9a3f1c85723fb84009db0888a261c678e4b2408e185b6bc1394a411a";

function webviewHtml(report) {
  const data =
    /(<script id="data" type="application\/json">)([^<]*)(<\/script>)/u;
  const match = data.exec(report);
  const template = report.replace(data, "$1$3");
  if (
    !match ||
    createHash("sha256").update(template).digest("hex") !== TEMPLATE
  ) {
    throw new Error(
      "Unexpected inspector template. Check the Spider CLI and extension versions.",
    );
  }
  JSON.parse(match[2]);
  // Downloads in a sandboxed webview are unreliable. Send only the result
  // strings to the extension, which opens an untitled JSON editor.
  const script = /<script>([\s\S]*?)<\/script>/u.exec(template)[1];
  const adapted = script.replace(
    /get\("download"\)\.addEventListener\("click",[\s\S]*?\n  \}\);/u,
    `const editor = acquireVsCodeApi();
  get("download").addEventListener("click", () => {
    editor.postMessage({ type: "matches", values: state.items.map(item => item.value) });
  });`,
  );
  const hash = createHash("sha256").update(adapted).digest("base64");
  const html = template
    .replace(script, () => adapted)
    .replace("Save matches", "Open matches")
    .replace(/script-src 'sha256-[^']+'/u, `script-src 'sha256-${hash}'`);
  return html.replace(data, () => match[0]);
}

function invoke(binary, args, cwd) {
  return new Promise((resolve, reject) => {
    execFile(
      binary,
      args,
      {
        cwd,
        timeout: 30000,
        killSignal: "SIGKILL",
        windowsHide: true,
        maxBuffer: 32 * 1024 ** 2,
      },
      (error, stdout, stderr) => {
        if (!error || error.code === 1) return resolve(stdout);
        if (error.code === "ENOENT")
          return reject(
            new Error(
              "Set bloodSpider.executable to the absolute path of Spider.",
            ),
          );
        if (error.signal === "SIGKILL")
          return reject(new Error("Spider timed out after 30 seconds."));
        reject(
          new Error(
            stderr.slice(0, 512).trim() ||
              `Spider failed (${error.code ?? error.signal}).`,
          ),
        );
      },
    );
  });
}

async function run(binary, html, { mode = "inspect", file, selector } = {}) {
  if (
    typeof binary !== "string" ||
    (binary !== "spider" && !isAbsolute(binary))
  ) {
    throw new Error(
      "Set bloodSpider.executable to an absolute path or spider.",
    );
  }
  if (Buffer.byteLength(html) > 2 * 1024 ** 2)
    throw new Error("Spider accepts up to 2 MiB of HTML.");
  const dir = await mkdtemp(join(tmpdir(), "blood-spider-"));
  try {
    // Always inspect an isolated snapshot of the editor buffer. The CLI
    // sees a fixed filename even when a file name resembles a URL or flag.
    const input = join(dir, "page.html");
    await writeFile(input, html, { mode: 0o600 });
    if (mode === "css" || mode === "xpath") {
      if (!selector?.trim() || selector.includes("\0"))
        throw new Error("Enter a valid selector.");
      const output = await invoke(
        binary,
        ["extract", input, "--" + mode, selector, "--values"],
        dir,
      );
      const values = JSON.parse(output);
      if (
        !Array.isArray(values) ||
        !values.every((v) => typeof v === "string")
      ) {
        throw new Error("Invalid selector reply from Spider.");
      }
      return values;
    }
    const args = ["inspect", input];
    if (mode === "schema" || mode === "baseline") {
      if (!isAbsolute(file)) throw new Error("Select a local JSON file.");
      args.push("--" + mode, file);
    } else if (mode !== "inspect") {
      throw new Error("Unknown inspection mode.");
    }
    const output = join(dir, "report.html");
    await invoke(binary, [...args, "--output", output], dir);
    return webviewHtml(await readFile(output, "utf8"));
  } finally {
    await rm(dir, { recursive: true, force: true });
  }
}

module.exports = { run, webviewHtml };
