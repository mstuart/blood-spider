import { expect, test } from "@playwright/test";

test.use({ javaScriptEnabled: false, viewport: { width: 320, height: 790 } });
for (const route of ["benchmarks", "report"]) {
  test(`compare directory readers in ${route}`, async ({ page }) => {
    await page.goto(`/${route}.html#directories`);
    const comparison = page.locator("#predicate-order");
    await expect(comparison).toContainText("47 expressions");
    const versions = comparison.getByRole("table").locator("tbody tr");
    await expect(versions.nth(0).locator("td")).toHaveText(["18", "0", "76"]);
    await expect(versions.nth(1).locator("td")).toHaveText(["94", "0", "0"]);
    expect(
      await comparison.evaluate(
        (node) => node.scrollWidth <= node.clientWidth + 1
      )
    ).toBe(true);
    const section = page.locator("#directories");
    const rows = section.getByRole("table").locator("tbody tr");
    await expect(rows).toHaveCount(3);
    await expect(rows.nth(0).locator("td")).toHaveText([
      "0.7438",
      "0.6838",
      "0.8924",
      "1",
    ]);
    await expect(rows.nth(2).locator("td")).toHaveText([
      "0.6410",
      "0.7592",
      "0.6447",
      "0",
    ]);
    await expect(section).toContainText("90 pages on 88 domains");
    await expect(section).toContainText("0.0395 to 0.1703");
    await expect(section).toContainText("over 2 MiB");
    await expect(section).toContainText("improved word F1 on 55 pages");
    await expect(section).toContainText("0.7749 mean word F1");
    expect(
      await section.evaluate((node) => node.scrollWidth <= node.clientWidth + 1)
    ).toBe(true);
  });
}
