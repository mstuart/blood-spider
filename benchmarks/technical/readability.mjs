// Pipe one UTF-8 HTML document to this process. Point NODE_PATH at an
// existing node_modules from ../snippets/readers/readability-js/package-lock.json.
// The caller supplies the time, memory and OS network limits.
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const maxBytes = 4 * 1024 ** 2;

async function input() {
  const chunks = [];
  let size = 0;
  for await (const chunk of process.stdin) {
    size += chunk.length;
    if (size > maxBytes) throw new Error();
    chunks.push(chunk);
  }
  return new TextDecoder("utf-8", { fatal: true }).decode(Buffer.concat(chunks, size));
}

const blocks = new Set([
  "ADDRESS", "ARTICLE", "ASIDE", "BLOCKQUOTE", "BR", "CAPTION", "DD", "DIV", "DL", "DT",
  "FIGCAPTION", "FIGURE", "FOOTER", "H1", "H2", "H3", "H4", "H5", "H6", "HEADER", "HR",
  "LI", "MAIN", "NAV", "OL", "P", "PRE", "SECTION", "TABLE", "TD", "TH", "TR", "UL",
]);

// Serialize only Readability's selected DOM. textContent joins <p>a</p><p>b</p>
// as "ab". Separate blocks that lack whitespace, preserving inline text and code.
function bodyText(root) {
  const chunks = [];
  let boundary = false;
  function visit(node) {
    if (node.nodeType === 3) {
      const text = node.textContent;
      if (!text) return;
      if (boundary && chunks.length && !/\s$/u.test(chunks.at(-1)) && !/^\s/u.test(text)) {
        chunks.push("\n");
      }
      chunks.push(text);
      boundary = false;
    } else if (node.nodeType === 1) {
      const block = blocks.has(node.nodeName);
      if (block) boundary = true;
      for (let child = node.firstChild; child; child = child.nextSibling) visit(child);
      if (block) boundary = true;
    }
  }
  visit(root);
  return chunks.join("");
}

function extract(html, Readability, JSDOM, VirtualConsole) {
  // jsdom defaults disable scripts and subresource loading. A fixed URL
  // resolves relative links without accepting a page URL or fetching one.
  const dom = new JSDOM(html, { url: "https://example.test/", virtualConsole: new VirtualConsole() });
  try {
    const article = new Readability(dom.window.document, { serializer: bodyText }).parse();
    if (article === null) return "";
    if (typeof article.content !== "string") throw new TypeError();
    return article.content;
  } finally {
    dom.window.close();
  }
}

let failure = "Usage: node readability.mjs < page.html";
try {
  if (process.argv.length !== 2) throw new Error();
  failure = "Expected one UTF-8 HTML document up to 4 MiB on stdin";
  const html = await input();
  failure = "Expected @mozilla/readability 0.6.0 and jsdom 31.3.0";
  if (require("@mozilla/readability/package.json").version !== "0.6.0" ||
      require("jsdom/package.json").version !== "31.3.0") throw new Error();
  const { Readability } = require("@mozilla/readability");
  const { JSDOM, VirtualConsole } = require("jsdom");
  failure = "Readability extraction failed";
  process.stdout.write(extract(html, Readability, JSDOM, VirtualConsole));
} catch {
  // Parser errors can contain source text. Only report the failed stage.
  console.error(failure);
  process.exitCode = 1;
}
