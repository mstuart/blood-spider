import { expect, test } from "@playwright/test";

test.use({ javaScriptEnabled: false, viewport: { width: 320, height: 790 } });
for (const route of ["benchmarks", "report"]) {
  test(`read the reserved article scores in ${route}`, async ({ page }) => {
    await page.goto(`/${route}.html#reserved-domains`);
    const section = page.locator("#reserved-domains");
    await expect(section.getByRole("table").locator("tbody tr")).toHaveCount(3);
    const content = await section.innerText();
    for (const value of [
      "330 articles",
      "320 domains",
      "0.9225",
      "0.9284",
      "0.9304",
      "0.9553",
      "8 articles",
      "0.9413",
      "10 articles",
      "295 articles",
    ]) {
      expect(content).toContain(value);
    }
    await expect(section.getByRole("link")).toHaveCount(3);
    expect(
      await section.evaluate((node) => node.scrollWidth <= node.clientWidth + 1)
    ).toBe(true);
  });
}
