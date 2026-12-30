import { access, readFile } from "node:fs/promises";
import { expect, test } from "@playwright/test";

const routes = ["/index.html", "/start.html", "/guide.html", "/api.html"];
const mobile = { width: 375, height: 812 };

for (const route of routes) {
  test(`${route} loads without errors and fits desktop and phone screens`, async ({
    page,
  }) => {
    const errors = [];
    page.on("pageerror", (error) => errors.push(error.message));
    page.on("response", (response) => {
      if (response.status() >= 400) {
        errors.push(`${response.status()} ${response.url()}`);
      }
    });
    page.on("requestfailed", (request) => errors.push(request.url()));
    await page.goto(route);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await expect(
      page.getByRole("navigation").locator('[aria-current="page"]')
    ).toHaveAttribute("href", route.slice(1));
    await page.evaluate(async () => {
      await document.fonts.ready;
    });
    const overflow = () =>
      page.evaluate(
        () =>
          document.documentElement.scrollWidth -
          document.documentElement.clientWidth
      );
    expect(await overflow()).toBe(0);
    await page.setViewportSize(mobile);
    await expect(
      page.getByRole("button", { name: "Toggle navigation" })
    ).toBeVisible();
    expect(await overflow()).toBe(0);
    expect(errors).toEqual([]);
  });
}

test("every local link has a destination and each fragment names an element", async ({
  context,
  request,
}) => {
  const ids = new Map();
  const links = new Set();
  const files = new Set();
  await Promise.all(
    routes.map(async (route) => {
      const page = await context.newPage();
      await page.goto(route);
      const { targets, hrefs, sources } = await page.evaluate(() => ({
        sources: [...document.links]
          .map((a) => a.href)
          .filter((url) =>
            url.startsWith("https://github.com/mstuart/blood-spider/blob/main/")
          ),
        targets: [...document.querySelectorAll("[id]")].map(
          (element) => element.id
        ),
        hrefs: [...document.links]
          .map((element) => new URL(element.href))
          .filter((url) => url.origin === location.origin)
          .map((url) => url.pathname + url.hash),
      }));
      expect(new Set(targets).size, route).toBe(targets.length);
      ids.set(route, new Set(targets));
      for (const url of sources) {
        files.add(new URL(url).pathname.split("/blob/main/")[1]);
      }
      for (const href of hrefs) {
        links.add(href);
      }
    })
  );
  await Promise.all(
    [...files].map((path) => access(new URL(`../../${path}`, import.meta.url)))
  );
  const missing = [];
  await Promise.all(
    [...links].map(async (href) => {
      const [path, hash] = href.split("#");
      const route = path === "/" ? "/index.html" : path;
      if (!(ids.has(route) || (await request.get(path)).ok())) {
        missing.push(href);
      }
      if (hash && !ids.get(route)?.has(decodeURIComponent(hash))) {
        missing.push(href);
      }
    })
  );
  expect(missing).toEqual([]);
});

test("the inspector compares both selectors against each example", async ({
  page,
  context,
}) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await page.goto("/");
  const layouts = page.getByRole("group", { name: "Page layout" });
  const toggle = page.getByRole("button", { name: "Show HTML" });
  const panel = page.locator(".scenario:visible");
  await expect(layouts.getByRole("button", { pressed: true })).toHaveText(
    "Conflict"
  );
  await expect(panel.locator("s")).toHaveText("49.00");
  async function checkCase(name, file, status) {
    await layouts.getByRole("button", { name, exact: true }).press("Enter");
    await expect(panel).toHaveCount(1);
    await expect(panel.locator(".finding strong")).toHaveText(status);
    const command = page.locator(".commands [data-case]:visible");
    await expect(command.locator("code")).toHaveText(
      `./spider extract examples/${file} --baseline baseline.json`
    );
    await expect(
      page.locator(".instructions [data-case]:visible")
    ).toContainText(status === "OK" ? "29.00" : "null");
    const html = await readFile(
      new URL(`../../examples/${file}`, import.meta.url),
      "utf8"
    );
    const readings = await panel
      .locator(".selection code")
      .evaluateAll((codes, content) => {
        const doc = new DOMParser().parseFromString(content, "text/html");
        return codes.map(
          (code) => doc.querySelector(code.textContent)?.textContent ?? "∅"
        );
      }, html);
    expect(readings).toHaveLength(2);
    await expect(panel.locator(".selection > :first-child")).toHaveText(
      readings
    );
    await toggle.click();
    await expect(panel.locator(".product")).toBeHidden();
    const snippet = panel.locator("pre code");
    await expect(snippet).toBeVisible();
    const markup = await snippet.textContent();
    expect(markup.replaceAll(/>\s+</gu, "><")).toBe(
      html
        .slice(html.indexOf("<article"), html.indexOf("</article>") + 10)
        .replaceAll(/>\s+</gu, "><")
    );
    await panel.getByRole("button", { name: "Copy code" }).click();
    await expect
      .poll(() => page.evaluate(() => navigator.clipboard.readText()))
      .toBe(markup);
    await toggle.click();
    await expect(panel.locator(".product")).toBeVisible();
  }
  await checkCase("Original", "original.html", "OK");
  await checkCase("Moved", "moved.html", "Candidate");
  await checkCase("Conflict", "changed.html", "Conflict");
});

test("the inspector fits a narrow phone in both modes", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 760 });
  await page.goto("/");
  const overflow = () =>
    page.evaluate(
      () =>
        document.documentElement.scrollWidth -
        document.documentElement.clientWidth
    );
  async function checkPhone(name) {
    await page.getByRole("button", { name, exact: true }).click();
    expect(await overflow()).toBe(0);
    const toggle = page.getByRole("button", { name: "Show HTML" });
    await toggle.click();
    await expect(page.locator(".scenario:visible pre")).toBeVisible();
    expect(await overflow()).toBe(0);
    await toggle.click();
  }
  await checkPhone("Original");
  await checkPhone("Moved");
  await checkPhone("Conflict");
});

test("theme choice persists across reloads and navigation", async ({
  page,
}) => {
  await page.goto("/");
  const root = page.locator("html");
  const toggle = page.getByRole("button", { name: "Switch theme" });
  await expect(root).toHaveCSS("color-scheme", "light");
  await toggle.click();
  await expect(root).toHaveCSS("color-scheme", "dark");
  await page.reload();
  await expect(root).toHaveCSS("color-scheme", "dark");
  await page
    .getByRole("navigation")
    .getByRole("link", { name: "Get started" })
    .click();
  await expect(root).toHaveCSS("color-scheme", "dark");
  await toggle.click();
  await page.reload();
  await expect(root).toHaveCSS("color-scheme", "light");
});

test("keyboard search opens a reference section and an example", async ({
  page,
}) => {
  await page.goto("/api.html");
  const target = page.locator("article h2").first();
  const fragment = await target.getAttribute("id");
  const heading = await target.textContent();
  await page.goto("/");
  const dialog = page.getByRole("dialog", { name: "Search documentation" });
  const input = dialog.getByRole("searchbox");
  await page.keyboard.press("/");
  await expect(input).toBeFocused();
  await input.press("Escape");
  await expect(dialog).toBeHidden();
  await page.getByRole("button", { name: "Search docs" }).click();
  await input.fill(heading);
  await dialog.locator(`a[href="api.html#${fragment}"]`).click();
  await expect(page).toHaveURL(`/api.html#${fragment}`);
  await expect(target).toBeInViewport();
  await page.keyboard.press("Control+k");
  await input.fill("missing-qxz");
  await expect(dialog).toContainText("No results");
  await input.fill("Check the price");
  await input.press("ArrowDown");
  const result = dialog.locator('a[href="index.html#example"]');
  await expect(result).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL("/index.html#example");
  await expect(page.locator("#example h2")).toBeInViewport();
  await expect(page.locator("#example h2")).toHaveText("Check the price");
});

test("mobile menu expands, collapses and links to the guide", async ({
  page,
}) => {
  await page.setViewportSize(mobile);
  await page.goto("/");
  const menu = page.getByRole("button", { name: "Toggle navigation" });
  const links = page.locator("#site-nav");
  await expect(links).toBeHidden();
  await menu.click();
  await expect(menu).toHaveAttribute("aria-expanded", "true");
  await expect(links).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(menu).toBeFocused();
  await expect(menu).toHaveAttribute("aria-expanded", "false");
  await expect(links).toBeHidden();
  await menu.press("Enter");
  await links.getByRole("link", { name: "Guide" }).click();
  await expect(page).toHaveURL("/guide.html");
  await expect(links).toBeHidden();
  await page
    .getByText("On this page", { exact: true })
    .filter({ visible: true })
    .click();
  const firstHeading = page.locator("article h2").first();
  const anchor = await firstHeading.getAttribute("id");
  await page.locator(".jump a").first().click();
  await expect(page).toHaveURL(`/guide.html#${anchor}`);
  await expect(firstHeading).toBeInViewport();
});

for (const width of [320, 390, 860, 1280]) {
  test(`reference tables fit a ${width}px screen`, async ({ page }) => {
    await page.setViewportSize({ width, height: 800 });
    await page.goto("/api.html");
    await page.evaluate(async () => {
      await document.fonts.ready;
    });
    const clipped = await page
      .locator(".matrix")
      .evaluateAll(
        (items) =>
          items.filter((item) => item.scrollWidth > item.clientWidth).length
      );
    expect(clipped).toBe(0);
  });
}

test("downloadable examples and source contain the documented files", async ({
  page,
  request,
}) => {
  await page.goto("/");
  await Promise.all(
    ["Download examples", "Download source"].map(async (label) => {
      const route = await page
        .getByRole("link", { name: label, exact: true })
        .getAttribute("href");
      const response = await request.get(`/${route}`);
      expect(response.ok()).toBe(true);
      const archive = await response.body();
      expect(archive.subarray(0, 4).toString("hex")).toBe("504b0304");
      expect(archive.includes("LICENSE")).toBe(true);
      expect(archive.includes("examples/changed.html")).toBe(true);
      expect(archive.includes("examples/product.json")).toBe(true);
      expect(archive.includes("node_modules/")).toBe(false);
      expect(archive.includes("docs/build.mjs")).toBe(
        label === "Download source"
      );
    })
  );
});
