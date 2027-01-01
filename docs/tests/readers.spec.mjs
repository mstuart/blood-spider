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

for (const route of ["benchmarks", "report"]) {
  test(`separate labeled articles from mixed pages on ${route}`, async ({
    page,
  }) => {
    await page.goto(`/${route}.html#readers`);
    const section = page.locator("#readers");
    await expect(section.getByRole("table")).toHaveCount(7);
    await expect(
      section.getByRole("table", { name: "Other WCXB page types by site" })
    ).toContainText("Spider focus");
    await expect(section).toContainText("253 pages from 240 screened sites");
    const combined = section.getByRole("table", {
      name: "All previously studied WCXB articles",
    });
    await expect(combined).toContainText("0.9517");
    await expect(combined).toContainText("0.9412");
    await expect(section).toContainText("775 articles across 754 sites");
    await expect(
      section.getByRole("table", { name: "Article regression checks" })
    ).toContainText("Spider 0.66 · 330");
    await expect(
      section.getByRole("table", { name: "Labeled WCXB articles" })
    ).toContainText("0.9553");
    await expect(
      section.getByRole("table", { name: "Prose reader accuracy by page" })
    ).toContainText("0.8749");
    await expect(
      section.getByRole("table", { name: "Mixed-page accuracy by site" })
    ).toContainText("0.8465");
    await expect(section).toContainText("no article labels");
    expect(
      await section.evaluate((node) => node.scrollWidth <= node.clientWidth + 1)
    ).toBe(true);
  });
}
