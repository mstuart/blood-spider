import { expect, test } from "@playwright/test";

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
