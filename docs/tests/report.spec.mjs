import { readFile } from "node:fs/promises";
import { expect, test } from "@playwright/test";

const benchmark = async (path) =>
  JSON.parse(
    await readFile(
      new URL(`../../benchmarks/${path}.json`, import.meta.url),
      "utf8"
    )
  );

test.use({
  javaScriptEnabled: false,
  offline: true,
  viewport: { width: 320, height: 790 },
});

test("the offline report separates first, revised, and archived results on a phone", async ({
  page,
}) => {
  const [
    html,
    first,
    revised,
    snippets,
    reviewedSnippets,
    speed,
    revisedSpeed,
  ] = await Promise.all([
    readFile(new URL("../dist/report.html", import.meta.url), "utf8"),
    benchmark("articles/results"),
    benchmark("articles/reviewed"),
    benchmark("snippets/results"),
    benchmark("snippets/reviewed"),
    benchmark("articles/throughput"),
    benchmark("articles/reviewed-throughput"),
  ]);
  await page.setContent(html);
  const replay = await benchmark("replay/results");
  await expect(page.locator("#replay tbody td")).toHaveText([
    replay.summary.record_ms.toFixed(2),
    "101",
    replay.summary.live_median_ms.toFixed(2),
    "101",
    replay.summary.export_median_ms.toFixed(2),
    "0",
  ]);
  const currentSpeed = await benchmark("quality/throughput-0.9.0");
  await Promise.all(
    Object.values(currentSpeed.results).map((run) =>
      expect(page.locator("#paired")).toContainText(
        run.pages_per_second.toFixed(1)
      )
    )
  );
  const catalog = await benchmark("catalog/spider-0.9.0");
  await expect(page.locator("#catalog tbody td")).toHaveText(
    ["Blood Spider", "goquery", "lxml", "Scrapling", "Cheerio"].flatMap(
      (name) =>
        ["parse", "reuse"].map((mode) =>
          catalog.summary.results[`${name}/${mode}`].median_ms.toFixed(4)
        )
    )
  );
  const paired = await benchmark("quality/results");
  const fresh = await benchmark("readability/results");
  await expect(page.locator("#paired tbody").first().locator("td")).toHaveText(
    [
      fresh.readers.spider.scores,
      fresh.readers.trafilatura.scores,
      ...[paired.snippets, paired.articles].flatMap(({ live }) => [
        live.article.scores.all,
        live.trafilatura_live.scores.all,
      ]),
    ].map((s) => s.f1.toFixed(4))
  );
  await page.locator("#paired summary").click();
  const scores = page.getByRole("table", { name: "Article extraction F1" });
  const f1 = ({ scores: runs }) =>
    [runs.test, runs.dev, runs.all].map((run) => run.f1.toFixed(3));
  await expect(scores.locator("tbody").first().locator("td")).toHaveText(
    [
      first.live.article,
      first.live.trafilatura_live,
      first.live.markdown,
    ].flatMap(f1)
  );
  const archive = scores.locator("tbody").last();
  await expect(archive).toContainText("rs_trafilatura");
  await expect(archive).toContainText("AutoExtract");
  await expect(page.locator("#review tbody td")).toHaveText(
    [first.live.article, revised.live.article].flatMap(f1)
  );
  await expect(page.locator("#snippets tbody td")).toHaveText(
    [snippets.live.article, snippets.live.trafilatura_live].flatMap(
      ({ scores: { all } }) => [
        all.f1.toFixed(4),
        String(all.fn),
        String(all.fp),
      ]
    )
  );
  await expect(page.locator("#snippet-review tbody td")).toHaveText(
    [
      reviewedSnippets.live.article,
      reviewedSnippets.live.trafilatura_live,
    ].flatMap(({ scores: run }) =>
      [run.test, run.dev, run.all].map((split) => split.f1.toFixed(4))
    )
  );
  await expect(page.locator("#columns tbody td")).toHaveText([
    "72",
    "216",
    "0",
    "72",
    "216",
    "0",
    "72",
    "0",
    "216",
    "288",
    "0",
    "0",
  ]);
  await expect(page.locator("#speed tbody td")).toHaveText(
    [speed, revisedSpeed].flatMap(({ results }) =>
      [results.article, results.trafilatura_live].flatMap((run) => [
        run.median_ms.toFixed(1),
        run.pages_per_second.toFixed(1),
      ])
    )
  );
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    320
  );
});
