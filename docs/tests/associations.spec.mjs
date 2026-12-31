import { expect, test } from "@playwright/test";

test.use({ javaScriptEnabled: false, viewport: { width: 320, height: 790 } });
for (const route of ["benchmarks", "report"]) {
  test(`read the grouped price results in ${route}`, async ({ page }) => {
    await page.goto(`/${route}.html#grouped-prices`);
    const section = page.locator("#grouped-prices");
    await expect(section.getByRole("table").locator("tbody tr")).toHaveCount(4);
    const content = await section.innerText();
    for (const value of [
      "294 checks",
      "222 valid prices",
      "0.9529",
      "0.9538",
      "23.94%",
      "210",
    ]) {
      expect(content).toContain(value);
    }
    await expect(section.getByRole("link")).toHaveCount(2);
    expect(
      await section.evaluate((node) => node.scrollWidth <= node.clientWidth + 1)
    ).toBe(true);
  });
}
