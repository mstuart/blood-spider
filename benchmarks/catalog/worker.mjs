import { readFileSync } from "node:fs";
import { hrtime } from "node:process";
import { load } from "cheerio";

const [path, mode, count] = process.argv.slice(2);
const html = readFileSync(path, "utf8");
const cached = mode === "reuse" ? load(html) : null;

function columns($) {
  return [
    $("div.slider-item strong").toArray().map(el => el.children[0].data),
    $("div.slider-item em").toArray().map(el => el.children[0].data),
    $("div.slider-item div.score").toArray().map(el => el.children[0].data),
    $("div.slider-item a").toArray().map(el => el.attribs.href),
    $("div.slider-item img").toArray().map(el => el.attribs.src),
  ];
}

for (let i = 0; i < Number(count); i++) {
  const start = hrtime.bigint();
  const values = columns(cached ?? load(html));
  const elapsed = Number(hrtime.bigint() - start);
  console.log(JSON.stringify([elapsed, values]));
}
