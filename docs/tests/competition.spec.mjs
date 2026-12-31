import { readFile } from "node:fs/promises";
import { expect, test } from "@playwright/test";

const { rounds } = JSON.parse(
  await readFile(
    new URL("../../benchmarks/competition/results.json", import.meta.url),
    "utf8"
  )
);
const [first] = rounds;
const { links, metadata, sitemap, tables, values } = rounds[5];

test.use({ javaScriptEnabled: false, viewport: { width: 320, height: 790 } });

for (const path of ["/benchmarks.html", "/report.html"]) {
  test(`0.10 scores and local timings match the measurements on ${path}`, async ({
    page,
  }) => {
    await page.goto(`${path}#competition`);
    const section = page.locator("#competition");
    const scores = section.getByRole("table", {
      name: "Correct results by task",
    });
    await expect(scores.locator("tbody td")).toHaveText([
      `${first.links.spider.correct}/${links.expected.length}`,
      `${links.spider.correct}/${links.expected.length}`,
      `Scrapy ${links.scrapy.correct}/${links.expected.length}`,
      `${first.sitemap.spider.correct}/${sitemap.cases}`,
      `${sitemap.spider.correct}/${sitemap.cases}`,
      `Scrapy ${sitemap.scrapy.correct}/${sitemap.cases}`,
      `${first.metadata.spider.correct}/${metadata.total}`,
      `${metadata.spider.correct}/${metadata.total}`,
      `Trafilatura ${metadata.trafilatura.correct}/${metadata.total}`,
      `${first.tables.spider.passed}/${tables.cases}`,
      `${tables.spider.passed}/${tables.cases}`,
      `markdownify ${tables.markdownify.passed}/${tables.cases}`,
    ]);
    const titles = section.getByRole("table", {
      name: "Title extraction time and output size",
    });
    await expect(titles.locator("tbody td")).toHaveText(
      [
        first.values.spider,
        values.spider,
        values.spider_values,
        values.scrapling,
        values.lxml,
      ].flatMap((run) => [
        run.median_ms.toFixed(2),
        run.output_bytes.toLocaleString("en-US"),
      ])
    );
    await expect(section).toContainText(
      `${tables.spider.median_ms.toFixed(2)} ms for all ${tables.cases} pages with one process per page and ${tables.spider_batch.median_ms.toFixed(2)} ms in one batch`
    );
    await expect(section.getByRole("link")).toHaveAttribute(
      "href",
      "https://github.com/mstuart/blood-spider/tree/v0.10.0/benchmarks/competition"
    );
    expect(
      await section.evaluate((node) => node.scrollWidth <= node.clientWidth)
    ).toBe(true);
  });
}
