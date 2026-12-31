import { expect, test } from "@playwright/test";

test.use({ javaScriptEnabled: false, viewport: { width: 320, height: 790 } });
for (const route of ["benchmarks", "report"]) {
  test(`check incremental reads and article replay in ${route}`, async ({
    page,
  }) => {
    await page.goto(`/${route}.html#incremental`);
    const section = page.locator("#incremental");
    await expect(section.getByRole("table")).toHaveCount(2);
    await expect(section.getByRole("table").locator("tbody tr")).toHaveCount(6);
    const content = await section.innerText();
    for (const value of [
      "5.98",
      "3.03 ms",
      "25,000 other tasks",
      "0.9542",
      "0.9681",
      "1,282 extra words",
      "27 matching words",
      "48.70%",
    ]) {
      expect(content).toContain(value);
    }
    await expect(section.getByRole("link")).toHaveCount(4);
    expect(
      await section.evaluate((node) => node.scrollWidth <= node.clientWidth + 1)
    ).toBe(true);
  });
}
