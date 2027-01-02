import { readFile } from "node:fs/promises";

const readExample = (file) => readFile(`../examples/${file}`, "utf8");
const product = JSON.parse(await readExample("product.json"));
const price = product.fields.find((field) => field.name === "price");
const examples = [
  {
    name: "Original",
    file: "original.html",
    status: "OK",
    outcome:
      "Both selectors find the same price. Spider returns <code>29.00</code> in <code>data.price</code> and exits with code <code>0</code>.",
    detail: "Both selectors point to the same price.",
    symbol: "check",
  },
  {
    name: "Moved",
    file: "moved.html",
    status: "Candidate",
    outcome:
      "Only the witness finds a price. Spider reports a candidate, sets <code>data.price</code> to <code>null</code>, and exits with code <code>1</code>.",
    detail: "Only the second selector finds 29.00. Review the match.",
    symbol: "move",
  },
  {
    name: "Conflict",
    file: "changed.html",
    status: "Conflict",
    outcome:
      "The selectors disagree. Spider reports a conflict, sets <code>data.price</code> to <code>null</code>, and exits with code <code>1</code>.",
    detail: "The old selector reads 49.00. The current price is 29.00.",
    symbol: "warn",
  },
];

function selectorRow(value, selector, kind) {
  return `<div class="selection ${kind}">${value}<span class="leader"></span><code>${selector}</code></div>`;
}
function extract(html, attr) {
  return html.match(new RegExp(`${attr}="price"[^>]*>([^<]+)<`, "u"))?.[1];
}

const article = /<article[\s\S]*?<\/article>/u;
const titleTag = /<h1>(?<title>[^<]+)<\/h1>/u;
const skuTag = /data-sku="(?<sku>[^"]+)"/u;
async function scenario(example, icon, block) {
  const { name, file, status, detail, symbol } = example;
  const html = await readExample(file);
  const source = html
    .match(article)[0]
    .replaceAll("\n  ", "\n")
    .replace("</s><strong", "</s>\n  <strong");
  const { title } = source.match(titleTag).groups;
  const { sku } = source.match(skuTag).groups;
  const old = extract(source, "class");
  const current = extract(source, "itemprop");
  const crossed = old && old !== current;
  const value = crossed ? `<s>${old}</s>` : `<span>${old ?? "∅"}</span>`;
  const css = selectorRow(
    value,
    price.css,
    crossed ? "crossed" : "primary-match"
  );
  const witness = selectorRow(
    `<strong>${current}</strong>`,
    price.witness,
    "witness"
  );
  return `<section class="scenario ${name.toLowerCase()}" id="case-${name}" ${name === "Conflict" ? "" : "hidden"}>
   <div class="sheet">
    <div class="product">
     <img class="notebook" src="notebook.svg" alt="Orange field notebook" width="260" height="320">
     <div class="product-copy">
      <span class="sku">SKU &nbsp;/&nbsp; ${sku}</span><h2>${title}</h2>
      ${css}${witness}
     </div>
    </div>
    ${block(source, "html", file)}
   </div>
   <p class="finding"><strong>${icon(symbol)} ${status}</strong><span>${detail}</span></p>
  </section>`;
}

export function guideDirectory(groups, icon, detailed = false) {
  const sections = groups.map(({ id, title, topics }) => {
    const links = topics.map((topic) => {
      const summary = detailed ? `<span>${topic.description}</span>` : "";
      return `<li><a class="index-link" href="${topic.id}.html">${topic.title}${icon("arrow")}${summary}</a></li>`;
    });
    return `<section><h3 id="guides-${id}"><a href="#guides-${id}">${title}</a></h3><ul>${links.join("")}</ul></section>`;
  });
  return `<div class="guide-groups">${sections.join("")}</div>`;
}

export async function home(icon, block, pages, groups) {
  const controls = examples
    .map(
      ({ name }) =>
        `<button type="button" data-scenario="${name}" aria-controls="case-${name}" aria-pressed="${name === "Conflict"}">${name}</button>`
    )
    .join("");
  const scenarios = await Promise.all(
    examples.map((example) => scenario(example, icon, block))
  );
  const record =
    "./spider record examples/original.html --schema examples/product.json --output baseline.json";
  const commands = examples
    .map(({ name, file }) => {
      const command = `./spider extract examples/${file} --baseline baseline.json`;
      return `<div data-case="${name}" ${name === "Conflict" ? "" : "hidden"}>${block(command, "sh", `02   Check ${file}`)}</div>`;
    })
    .join("");
  const outcomes = examples
    .map(
      ({ name, outcome }) =>
        `<span data-case="${name}" ${name === "Conflict" ? "" : "hidden"}>${outcome}</span>`
    )
    .join("");
  return `<div class="hero">
   <section class="intro">
     <div class="eyebrow"><span class="slashes"></span> Blood library &amp; CLI</div>
     <h1>Web scraping<br><em>with tests.</em></h1>
     <p>Your selector still matches. The price is wrong. Compare two selectors and catch the mismatch before you import the row.</p>
     <div class="ctas"><a class="primary" href="start.html">Get started ${icon("arrow")}</a><a class="secondary" href="blood-spider-0.70.0.zip" download>${icon("download")}Download source</a></div>
   </section>
   <section id="inspector" aria-label="Inspect a product page">
    <div class="controls">
     <div class="choices" role="group" aria-label="Page layout">${controls}</div>
     <button type="button" id="html-toggle" aria-pressed="false" aria-label="Show HTML">${icon("code")} HTML</button>
    </div>
    <div aria-live="polite">${scenarios.join("")}</div>
   </section>
  </div>
  <section class="example" id="example">
   <div class="instructions">
    <div class="eyebrow"><span class="slashes"></span> Offline example</div>
    <h2>Check the price</h2>
    <p>Switch between Original, Moved, and Conflict. A second selector, called a <em>witness</em>, checks the value found by <code>${price.css}</code>. <a class="inline-link" href="inspect-demo.html">Try the selector inspector</a>.</p>
    <p><a class="inline-link" href="start.html">Get Spider</a> and run both commands from the folder containing <code>examples/</code>. ${outcomes}</p>
    <a class="text-link" href="blood-spider-examples-0.70.0.zip" download>${icon("download")}Download examples</a>
   </div>
   <div class="commands">
    ${block(record, "sh", "01   Record the original page")}
    ${commands}
   </div>
  </section>
  <section class="index"><h2>Documentation</h2>${pages
    .slice(1)
    .map(
      ({ id, title, description }, i) =>
        `<a class="index-link" href="${id}.html"><span>${String(i + 1).padStart(2, "0")}</span><strong>${title}</strong><p>${description}</p>${icon("arrow")}</a>`
    )
    .join("")}</section>
  <section class="directory"><h2>Browse guides by task</h2>${guideDirectory(groups, icon)}</section>`;
}
