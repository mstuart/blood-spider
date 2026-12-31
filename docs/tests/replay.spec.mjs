import { readFile } from "node:fs/promises";
import { expect, test } from "@playwright/test";

test.use({ javaScriptEnabled: false, viewport: { width: 320, height: 790 } });

for (const route of ["report", "benchmarks"]) {
  test(`show reader and worker results on ${route} without scripts`, async ({
    page,
  }) => {
    await page.goto(`/${route}.html#body-replay`);
    const deep = page.locator("#deep-pages");
    await expect(deep).toContainText("0.8457");
    await expect(deep).toContainText("0.8513");
    const sparse = page.locator("#slow-pages");
    await expect(sparse).toContainText("342.36");
    await expect(sparse).toContainText("228.12");
    const mixed = page.locator("#mixed-first");
    await expect(mixed).toContainText("0.7267");
    await expect(mixed).toContainText("0.8532");
    await expect(mixed).toContainText("0.8528");
    const later = page.locator("#mixed-later");
    await expect(later).toContainText("0.8617");
    await expect(later).toContainText("0.8257");
    await expect(later).toContainText("0.8313");
    await expect(later).toContainText("212 pages remain reserved");
    const fields = page.locator("#attribute-coverage");
    await expect(fields).toContainText("3,195");
    await expect(fields).toContainText("428");
    const windows = page.locator("#small-windows");
    await expect(windows).toContainText("336.14");
    await expect(windows).toContainText("1032.67");
    const first = page.locator("#first-295");
    await expect(first).toContainText("0.9287");
    await expect(first).toContainText("0.9442");
    await expect(first).toContainText("includes zero");
    const revised = page.locator("#revised-295");
    await expect(revised).toContainText("0.9605");
    await expect(revised).toContainText("5.99%");
    await expect(revised).toContainText("known articles");
    const reader = page.locator("#body-replay");
    await expect(reader).toContainText("0.9356");
    await expect(reader).toContainText("0.9239");
    await expect(reader).toContainText("during development");
    const section = page.locator("#baseline-index");
    const samples = JSON.parse(
      await readFile("../benchmarks/indexing/results.json", "utf8")
    );
    const rows = section.getByRole("table").locator("tbody tr");
    await expect(rows).toHaveCount(4);
    const expected = ["schema", "strict", "recover", "sparse"].map((mode) => {
      const times = samples.rows
        .map((trial) => trial[mode].find(([name]) => name === "0.22.0")[1])
        .sort((a, b) => a - b);
      const median = (times[17] + times[18]) / 2e6;
      return median.toFixed(2);
    });
    await expect(rows.locator("td:nth-of-type(2)")).toHaveText(expected);
    const fit = await Promise.all(
      [
        deep,
        sparse,
        mixed,
        later,
        fields,
        windows,
        first,
        revised,
        reader,
        section,
      ].map((node) =>
        node.evaluate((el) => el.scrollWidth <= el.clientWidth + 1)
      )
    );
    expect(fit).toEqual(new Array(10).fill(true));
  });
}
