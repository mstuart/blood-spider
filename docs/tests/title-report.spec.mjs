import { readFile } from "node:fs/promises";
import { expect, test } from "@playwright/test";

test.use({ javaScriptEnabled: false, viewport: { width: 320, height: 790 } });

for (const route of ["report", "benchmarks"]) {
  test(`check 0.20 title and price comparisons on ${route}`, async ({
    page,
  }) => {
    await page.goto(`/${route}.html#saved-titles`);
    const section = page.locator("#saved-titles");
    const rows = section.getByRole("table").locator("tbody tr");
    await expect(rows).toHaveCount(10);
    const { samples } = JSON.parse(
      await readFile("../benchmarks/titles/titles.json", "utf8")
    );
    const timings = Object.values(samples)
      .map((runs) => runs.map((r) => r.ns).sort((a, b) => a - b)[1] / 1e9)
      .sort((a, b) => a - b);
    const values = await rows.locator("td:first-of-type").allTextContents();
    for (const [index, time] of timings.entries()) {
      expect(Math.abs(Number(values[index]) - time)).toBeLessThan(0.000_501);
    }
    await expect(section).toContainText("222 correct prices");
    await expect(section).toContainText("withheld 72");
    await expect(section).toContainText("exclude the network");
    const reuse = page.locator("#worker-reuse");
    await expect(reuse).toContainText("35 of 36 rounds");
    await expect(reuse).toContainText("14.33 ms");
    await expect(reuse).toContainText("4.21 ms");
    await expect(reuse).toContainText("3.65 ms");
    await expect(reuse).toContainText("withheld 72");
    expect(
      await reuse.evaluate((node) => node.scrollWidth <= node.clientWidth + 1)
    ).toBe(true);
    expect(
      await section.evaluate((node) => node.scrollWidth <= node.clientWidth + 1)
    ).toBe(true);
  });
}
