import { readFile } from "node:fs/promises";
import { expect, test } from "@playwright/test";

const dataPattern =
  /(?<opening><script id="data" type="application\/json">)[\s\S]*?<\/script>/u;

test("the offline inspector separates native evidence from live selector previews", async ({
  page,
}) => {
  const failures = [];
  page.on("pageerror", (e) => failures.push(e.message));
  await page.goto("/inspect.html");
  await page.getByRole("link", { name: "interactive example" }).click();
  await expect(page.locator("#fields")).toContainText("conflict");
  await expect(page.locator(".signals strong")).toHaveText([
    "29.00",
    "49.00",
    "29.00",
    "0/100",
  ]);
  await expect(page.locator("#values")).toContainText("49.00");
  await expect(page.locator("#scope")).toBeChecked();
  await page.getByRole("button", { name: "Witness", exact: true }).click();
  await expect(page.locator("#values")).toContainText("29.00");
  await expect(page.locator('#tree [aria-pressed="true"]')).toHaveCount(1);
  await page.locator("#selector").fill("[");
  await page.locator("#selector").press("Enter");
  await expect(page.locator("#count")).toContainText("Invalid CSS");
  await page.locator("#tree .node").filter({ hasText: "Field Notes" }).click();
  await expect(page.locator("#selector")).toHaveValue("h1");
  await expect(page.locator("#count")).toHaveText("1 match");
  await page.locator("#language").selectOption("XPath");
  await page.locator("#selector").fill("//article/@data-sku");
  await page.getByRole("button", { name: "Run query" }).click();
  await expect(page.locator("#values")).toContainText("FN-01");
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Save matches" }).click();
  expect(
    JSON.parse(await readFile(await (await download).path(), "utf8"))
  ).toEqual(["FN-01"]);
  await page.getByRole("button", { name: "Reset" }).click();
  await expect(page.locator("#selector")).toHaveValue(".price");
  await page.locator("#scope").uncheck();
  await page.locator("#selector").fill("html[lang=en]");
  await page.locator("#selector").press("Enter");
  await expect(page.locator("#count")).toHaveText("1 match");
  expect(failures).toEqual([]);
});
test("untrusted markup remains inert and long lists stay navigable on phones", async ({
  page,
}) => {
  const attempts = [];
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route("**/inspect-demo.html", async (route) => {
    const response = await route.fetch();
    const source = await response.text();
    const html = `<article><img src="https://example.invalid/request" onerror="alert(1)"><script>alert(2)</script><iframe src="https://example.invalid/"></iframe>${"<p>page</p>".repeat(240)}</article>`;
    const replacement = JSON.stringify({
      html,
      baseline: [],
      rows: [],
      schema: null,
    }).replaceAll("<", "\\u003c");
    const edited = source.replace(
      dataPattern,
      (_, opening) => `${opening + replacement}</script>`
    );
    await route.fulfill({ response, body: edited });
  });
  await page.route("https://example.invalid/**", async (route) => {
    attempts.push(route.request().url());
    await route.abort();
  });
  page.on("dialog", async (d) => {
    attempts.push(d.message());
    await d.dismiss();
  });
  await page.setViewportSize({ width: 320, height: 720 });
  await page.goto("/inspect-demo.html");
  await page.locator("#selector").fill("p");
  await page.locator("#selector").press("Enter");
  await expect(page.locator("#count")).toHaveText("240 matches");
  await expect(page.locator(".value")).toHaveCount(100);
  await page.locator("#later").click();
  await expect(page.locator("#range")).toHaveText("101–200 of 240");
  await expect(page.locator("iframe, img")).toHaveCount(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    320
  );
  expect(attempts).toEqual([]);
  expect(errors).toEqual([]);
});

test("schema previews keep projected attributes and XPath within each product", async ({
  page,
}) => {
  await page.route("**/inspect-demo.html", async (route) => {
    const response = await route.fetch();
    const source = await response.text();
    const fields = [
      { name: "sku", xpath: "//b/@data-id" },
      { name: "link", css: "a::attr(href)", witness: ".destination" },
      { name: "path", xpath: "//a/@href", witness: ".destination" },
    ];
    const data = {
      html: '<article><b data-id="A"></b><a href="/a" class="destination">One</a></article><article><b data-id="B"></b><a href="/b" class="destination">Two</a></article>',
      schema: { rows: "article", key: "sku", fields },
      baseline: [],
      rows: ["A", "B"].map((key) => ({
        key,
        checks: fields.map(({ name }) => ({
          name,
          status: "ok",
          confidence: 100,
          value: name === "sku" ? key : `/${key.toLowerCase()}`,
        })),
      })),
    };
    const edited = source.replace(
      dataPattern,
      (_, opening) => `${opening + JSON.stringify(data)}</script>`
    );
    await route.fulfill({ response, body: edited });
  });
  await page.goto("/inspect-demo.html");
  await expect(page.locator("#scope")).toBeChecked();
  await expect(page.locator("#values")).toContainText("A");
  await page.locator("#row").selectOption({ index: 1 });
  await page.locator("#fields button").nth(1).click();
  await page.getByRole("button", { name: "Witness", exact: true }).click();
  await expect(page.locator("#attr")).toHaveValue("href");
  await expect(page.locator("#values")).toContainText("/b");
  await page.locator("#fields button").nth(2).click();
  await expect(page.locator("#selector")).toHaveValue(".//a/@href");
  await expect(page.locator("#count")).toHaveText("1 match");
  await page.getByRole("button", { name: "Witness", exact: true }).click();
  await expect(page.locator("#values")).toContainText("/b");
});
