import { expect, test } from "@playwright/test";

test.use({ javaScriptEnabled: false, viewport: { width: 320, height: 790 } });
for (const path of ["/benchmarks.html", "/report.html"]) {
  test(`0.11 compares the same labeled cases on ${path}`, async ({ page }) => {
    await page.goto(`${path}#iterations`);
    const section = page.locator("#iterations");
    await expect(section.locator("tbody td")).toHaveText([
      "1/38",
      "38/38",
      "8/38",
      "38/38",
      "7/26",
      "26/26",
    ]);
    await expect(section.getByRole("link")).toHaveAttribute(
      "href",
      "https://github.com/mstuart/blood-spider/tree/v0.11.0/benchmarks/iterations"
    );
    const fits = await section.evaluate(
      (node) => node.scrollWidth <= node.clientWidth + 1
    );
    expect(fits).toBe(true);
  });
}
