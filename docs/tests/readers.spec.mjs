import { readFile } from "node:fs/promises";
import { expect, test } from "@playwright/test";

const read = async (path) =>
  JSON.parse(await readFile(`../benchmarks/${path}.json`, "utf8"));

const siteScores = ({ word, four }) => [
  word.site_f1.toFixed(4),
  four.site_f1.toFixed(4),
];

test.use({ javaScriptEnabled: false, viewport: { width: 320, height: 790 } });
for (const route of ["benchmarks", "report"]) {
  test(`read the WCXB and memory results in ${route}`, async ({ page }) => {
    await page.goto(`/${route}.html#wcxb`);
    const section = page.locator("#wcxb");
    await expect(section.getByRole("table").locator("tbody tr")).toHaveCount(3);
    const content = await section.innerText();
    for (const value of [
      "143 domains",
      "0.9505",
      "0.9681",
      "10 previously",
      "15.22 seconds",
      "38.3 MiB",
    ]) {
      expect(content).toContain(value);
    }
    await expect(section.getByRole("link")).toHaveCount(4);
    expect(
      await section.evaluate((node) => node.scrollWidth <= node.clientWidth + 1)
    ).toBe(true);
  });
}

for (const route of ["benchmarks", "report"]) {
  test(`separate labeled articles from mixed pages on ${route}`, async ({
    page,
  }) => {
    await page.goto(`/${route}.html#readers`);
    const section = page.locator("#readers");
    const [first, development, cohorts, stories, prose, focus] =
      await Promise.all([
        read("wcxb/mixed_sites/results"),
        read("wcxb/mixed_sites/development"),
        read("wcxb/guides65/cohorts67"),
        read("wcxb/readers64/results67"),
        read("reader_throughput/all67"),
        read("regions/focus67"),
      ]);
    const current = development.summary;
    const table = (name) => section.getByRole("table", { name });
    await expect(section.getByRole("table")).toHaveCount(4);
    const stories69 = (await read("wcxb/guides65/article69")).summary;
    const sites69 = (await read("wcxb/mixed_sites/focus69")).summary.groups;
    await expect(
      table("Spider 0.69 on 775 articles").locator("tbody td")
    ).toHaveText(
      ["default", "resolve_streams", "trafilatura"].flatMap((name) => {
        const row = stories69.pooled.readers[name];
        return [row.word_f1.toFixed(4), row.four_f1.toFixed(4)];
      })
    );
    const checkGroup = (name, cohort) =>
      expect(table(`Spider 0.69 on ${name}`).locator("tbody td")).toHaveText(
        ["after", "trafilatura"].flatMap((key) =>
          siteScores(cohort.readers[key])
        )
      );
    await checkGroup("253 mixed pages", sites69.mixed_sites);
    await checkGroup("102 other mixed pages", sites69.transfer);
    const { workers } = stories69.timing;
    await expect(
      table("Spider 0.69 speed and memory").locator("tbody td")
    ).toHaveText(
      [
        workers.default,
        workers.resolve_streams,
        workers.trafilatura,
        sites69.mixed_sites.timing.after,
        sites69.mixed_sites.timing.trafilatura,
      ].flatMap((row) => [
        row.pages_s.toFixed(1),
        (row.retained_pss_kib / 1024).toFixed(1),
      ])
    );
    expect(
      await section.evaluate((node) => node.scrollWidth <= node.clientWidth + 1)
    ).toBe(true);
    await section
      .locator("summary")
      .filter({ hasText: "Earlier reader results" })
      .click();
    await expect(section.getByRole("table")).toHaveCount(14);
    const cost = await read("wcxb/mixed_sites/cost");
    await expect(
      table("Spider 0.68 and Trafilatura on 253 mixed pages").locator(
        "tbody td"
      )
    ).toHaveText(
      ["spider", "trafilatura"].flatMap((key) => {
        const row = cost.summary.timing.readers[key];
        return [
          row.pages_s.toFixed(1),
          (row.median_retained_pss_kib / 1024).toFixed(1),
        ];
      })
    );
    const newer = await read("wcxb/guides65/cohorts68");
    const means = newer.pooled.mean_page_four_f1;
    await expect(section).toContainText(
      `Spider ${means.spider.toFixed(4)} and Trafilatura ${means.trafilatura.toFixed(4)}`
    );
    await expect(section).toContainText("253 pages from 240 screened sites");
    await expect(section).toContainText(
      "Spider 0.67 development check on the same pages"
    );
    await expect(
      table("First WCXB comparison by site, Spider 0.66").locator("tbody td")
    ).toHaveText(
      ["spider", "trafilatura"].flatMap((key) =>
        siteScores(first.summary.readers[key])
      )
    );
    await expect(
      table("WCXB development check by site, Spider 0.67").locator("tbody td")
    ).toHaveText(
      ["spider", "trafilatura"].flatMap((key) =>
        siteScores(current.readers[key])
      )
    );
    const transfer = await read("wcxb/transfer/results");
    await expect(section).toContainText(
      "Transfer check on 102 pages from 92 sites"
    );
    await expect(
      table("WCXB transfer check by site, Spider 0.67").locator("tbody td")
    ).toHaveText(
      ["spider", "trafilatura"].flatMap((key) =>
        siteScores(transfer.summary.readers[key])
      )
    );
    const { wins, losses, ties } = current.vs_spider_066.word;
    await expect(section).toContainText(
      wins || losses
        ? `fell on ${losses}, and stayed the same on ${ties}.`
        : `Word F1 matched Spider 0.66 on all ${ties} pages.`
    );
    await expect(
      table("Warm readers on Linux")
        .locator("tbody tr")
        .filter({ has: page.getByRole("rowheader", { name: "· 253" }) })
        .locator("td")
    ).toHaveText(
      ["spider", "trafilatura"].flatMap((key) => {
        const row = current.timing.readers[key];
        return [
          row.pages_s.toFixed(1),
          (row.median_retained_pss_kib / 1024).toFixed(1),
        ];
      })
    );
    const combined = table("All previously studied WCXB articles");
    await expect(combined.locator("tbody th")).toHaveText([
      "Spider 0.66",
      "Spider 0.67",
      "Trafilatura",
    ]);
    await expect(combined.locator("tbody td")).toHaveText(
      ["previous", "spider", "trafilatura"].flatMap((key) => {
        const { word, four } = cohorts.pooled.scores[key];
        return [word.f1.toFixed(4), four.f1.toFixed(4)];
      })
    );
    await expect(section).toContainText("775 articles across 754 sites");
    await expect(table("Article regression checks")).toContainText(
      "Spider 0.67 · 330"
    );
    await expect(table("Labeled WCXB articles")).toContainText(
      stories.summary.readers.article.word.f1.toFixed(4)
    );
    await expect(table("Prose reader accuracy by page")).toContainText(
      prose.summary.spider.word_f1.toFixed(4)
    );
    await expect(table("Mixed-page accuracy by site")).toContainText(
      focus.summary.readers.candidate.word.site_f1.toFixed(4)
    );
    await expect(section).toContainText("no article labels");
    expect(
      await section.evaluate((node) => node.scrollWidth <= node.clientWidth + 1)
    ).toBe(true);
  });
}
