import { expect, test } from "@playwright/test";

test.use({ javaScriptEnabled: false, viewport: { width: 320, height: 790 } });
for (const route of ["benchmarks", "report"]) {
  test(`read HTTPS measurements on ${route}`, async ({ page }) => {
    await page.goto(`/${route}.html#large-https`);
    const section = page.locator("#large-https");
    const rows = section.getByRole("table").locator("tbody tr");
    await expect(rows).toHaveCount(3);
    await expect(rows.nth(0)).toContainText("650.11");
    await expect(rows.nth(1)).toContainText("372.68");
    await expect(rows.nth(2)).toContainText("1123.18");
    await expect(section).toContainText("off by default");
    expect(
      await section.evaluate((node) => node.scrollWidth <= node.clientWidth + 1)
    ).toBe(true);
  });
}
