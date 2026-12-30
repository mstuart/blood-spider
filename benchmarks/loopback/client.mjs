import { load } from "cheerio";

const origin = process.argv[2];
if (!/^http:\/\/127\.0\.0\.1:\d+$/u.test(origin)) throw Error("Expected loopback");
async function read(path) {
  const response = await fetch(origin + path, { redirect: "error" });
  if (!response.ok) throw Error("Unexpected status");
  return response.text();
}
if ((await read("/robots.txt")) !== "User-agent: *\nAllow: /\n") throw Error("Unexpected policy");
const home = load(await read("/"));
const links = home("a[href]").map((_, a) => home(a).attr("href")).get();
const values = [];
for (const link of links) {
  const $ = load(await read(link));
  values.push(...$("article.product a.title").map((_, el) => $(el).text()).get());
}
console.log(JSON.stringify(values));
