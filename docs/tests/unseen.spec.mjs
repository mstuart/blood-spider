import { expect, test } from "@playwright/test";

test.use({ javaScriptEnabled: false, viewport: { width: 320, height: 790 } });

for (const route of ["report", "benchmarks"]) {
  test(`compare held-out article readers on ${route}`, async ({ page }) => {
    await page.goto(`/${route}.html#held-out`);
    const section = page.locator("#held-out");
    await expect(section.getByRole("table").locator("tbody tr")).toHaveCount(3);
    await expect(section).toContainText("33 pages");
    await expect(section).toContainText("0.8829");
    await expect(section).toContainText("0.9239");
    await expect(section.getByRole("link")).toHaveAttribute(
      "href",
      "https://github.com/mstuart/blood-spider/tree/v0.13.0/benchmarks/unseen"
    );
    expect(
      await section.evaluate((node) => node.scrollWidth <= node.clientWidth + 1)
    ).toBe(true);
  });
}
