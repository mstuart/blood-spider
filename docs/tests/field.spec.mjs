import { expect, test } from "@playwright/test";

test.use({ javaScriptEnabled: false, viewport: { width: 320, height: 790 } });

for (const route of ["benchmarks", "report"]) {
  test(`read all 0.12 comparisons without JavaScript in ${route}`, async ({
    page,
  }) => {
    await page.goto(`/${route}.html#field`);
    const section = page.locator("#field");
    await expect(section.getByRole("table")).toHaveCount(3);
    await expect(
      section.getByRole("table").first().locator("tbody tr")
    ).toHaveCount(10);
    await expect(section).toContainText("0.9331 F1");
    await expect(section).toContainText("100,000 duplicates");
    await expect(
      section.getByRole("row", { name: "Spider auto 2" })
    ).toBeVisible();
    await expect(section.getByRole("link")).toHaveAttribute(
      "href",
      "https://github.com/mstuart/blood-spider/tree/v0.12.0/benchmarks/field"
    );
    expect(
      await section.evaluate((node) => node.scrollWidth <= node.clientWidth + 1)
    ).toBe(true);
  });
}
