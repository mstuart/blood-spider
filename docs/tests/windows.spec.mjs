import { readFile } from "node:fs/promises";
import { expect, test } from "@playwright/test";

const read = async (name) =>
  JSON.parse(
    await readFile(
      new URL(`../../benchmarks/windows/${name}.json`, import.meta.url),
      "utf8"
    )
  );

const { summary } = await read("results");
const { median_ms: times } = await read("pool");

test.use({ javaScriptEnabled: false, viewport: { width: 320, height: 790 } });

for (const route of ["benchmarks", "report"]) {
  test(`compare fixed batches with request windows in ${route}`, async ({
    page,
  }) => {
    await page.goto(`/${route}.html#windows`);
    const section = page.locator("#windows");
    const table = section.getByRole("table", {
      name: "Median pages per second by request schedule",
    });
    await expect(table.locator("tbody th")).toHaveText([
      "HTTP, uniform",
      "HTTP, mixed",
      "HTTPS, uniform",
      "HTTPS, mixed",
    ]);
    await expect(table.locator("tbody td")).toHaveText(
      ["http_constant", "http_mixed", "https_constant", "https_mixed"].flatMap(
        (key) =>
          ["baseline", "fixed", "window"].map((mode) =>
            summary[key][mode].median_pages_per_s.toFixed(0)
          )
      )
    );
    await expect(section).toContainText("--jobs 4 --window 16");
    await expect(section).toContainText(
      `${summary.http_mixed.window_faster_than.fixed} of 6 HTTP rounds and ${summary.https_mixed.window_faster_than.fixed} of 6 HTTPS rounds`
    );
    await section.locator("summary").click();
    const details = section.locator("details p").last();
    await expect(details).toBeVisible();
    await expect(details).toContainText(
      `${times.mixed.fixed.toFixed(1)} ms with fixed batches and ${times.mixed.window.toFixed(1)} ms with a window`
    );
    await expect(details).toContainText(
      `${times.uniform.fixed.toFixed(1)} ms and ${times.uniform.window.toFixed(1)} ms`
    );
    await expect(section.getByRole("link")).toHaveAttribute(
      "href",
      "https://github.com/mstuart/blood-spider/tree/v0.13.0/benchmarks/windows"
    );
    expect(
      await section.evaluate((node) => node.scrollWidth <= node.clientWidth + 1)
    ).toBe(true);
  });
}
