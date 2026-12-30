import { readFileSync } from "node:fs";
import { load } from "cheerio";

const [path, mode, count] = process.argv.slice(2);
const html = readFileSync(path, "utf8");
for (let round = 0; round < Number(count); round++) {
  const started = process.hrtime.bigint();
  const $ = load(html);
  const values = $("article.product a.title")
    .map((_, el) => (mode === "text" ? $(el).text() : $(el).attr("href")))
    .get();
  const nanos = Number(process.hrtime.bigint() - started);
  console.log(JSON.stringify([nanos, values]));
}
