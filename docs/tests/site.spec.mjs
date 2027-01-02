import { execFileSync } from "node:child_process";
import { access, readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { expect, test } from "@playwright/test";

const flatFile = /^[a-z0-9.-]+$/u;
const topics = [
  "inspect",
  "refresh",
  "detail",
  "filters",
  "requests-api",
  "offline",
  "audit",
  "journal",
  "journal-window",
  "prepared",
  "discover",
  "memory",
  "articles",
  "collections",
  "jsonld",
  "adaptive",
  "https",
  "rolling",
  "query",
  "request",
  "browser",
  "agents",
  "webmcp",
  "jobs",
  "homebrew",
  "docker",
  "xpath",
  "pipeline",
  "frontier",
  "documents",
  "operations",
  "integrations",
].map((id) => `/${id}.html`);
const routes = [
  "/index.html",
  "/start.html",
  "/guide.html",
  "/examples.html",
  "/api.html",
  "/benchmarks.html",
  ...topics,
];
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
      page.getByRole("navigation").locator("[aria-current]")
    ).toHaveAttribute(
      "href",
      topics.includes(route) ? "guide.html" : route.slice(1)
    );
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
  page,
  request,
}) => {
  const ids = new Map();
  const links = new Set();
  const files = new Set();
  async function checkRoute(route) {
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
  }
  for (const route of routes) {
    // biome-ignore lint/performance/noAwaitInLoops: Reuse one tab so memory stays bounded as the guide grows.
    await checkRoute(route);
  }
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

const markdownLink = /\]\((?<file>[a-z0-9-]+\.md)(?:#[a-z0-9-]+)?\)/gu;
const fencedCode = /^```[^\n]*\n[\s\S]*?^```$/gmu;

test("the agent index links to every Markdown guide and preserves code", async ({
  request,
}) => {
  const response = await request.get("/llms.txt");
  expect(response.headers()["content-type"]).toContain("text/plain");
  const index = await response.text();
  expect(index).toContain("./spider test examples/regression.json");
  expect(index).toContain("agents.md#export-a-paginated-catalog");
  expect(index).toContain("agents.md#handle-the-exit-code");
  expect(index).toContain("agents.md#prioritize-files-for-review");
  expect(index).toContain("agents.md#find-a-button-missing-from-markdown");
  expect(index).toContain("agents.md#check-a-saved-article-before-answering");
  expect(index).toContain("agents.md#check-which-items-a-finding-covers");
  expect(index).toContain(
    "agents.md#distinguish-an-announcement-from-a-suggestion"
  );
  const agents = await request.get("/agents.md");
  expect(await agents.text()).toContain("benchmarks/local_pages/intervals.py");
  const files = new Set(
    Array.from(index.matchAll(markdownLink), (link) => link.groups.file)
  );
  const pages = ["start.md", "guide.md", "api.md"];
  const mirrors = topics.map((route) => `${route.slice(1, -5)}.md`);
  expect([...files].sort()).toEqual(
    [...pages, "examples.md", ...mirrors].sort()
  );
  await Promise.all(
    [...files].map(async (file) => {
      const raw = await request.get(`/${file}`);
      expect(raw.headers()["content-type"]).toContain("text/markdown");
      let source = file;
      if (file === "examples.md") {
        source = "../examples/README.md";
      } else if (pages.includes(file)) {
        source = `pages/${file}`;
      }
      const input = await readFile(source, "utf8");
      expect((await raw.text()).match(fencedCode), file).toEqual(
        input.match(fencedCode)
      );
    })
  );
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
  const status = dialog.getByRole("status");
  await expect(status).toContainText("No results");
  await expect(dialog.getByRole("link")).toHaveCount(0);
  await input.fill("Check the price");
  await expect(status).toContainText("Showing 10 of");
  await expect(dialog.getByRole("link")).toHaveCount(10);
  await expect(input).toBeFocused();
  await input.press("ArrowDown");
  const result = dialog.locator('a[href="index.html#example"]');
  await expect(result).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL("/index.html#example");
  await expect(page.locator("#example h2")).toBeInViewport();
  await expect(page.locator("#example h2")).toHaveText("Check the price");
});

test("examples open from the phone menu with local guides, files, and downloads", async ({
  page,
}) => {
  await page.setViewportSize(mobile);
  await page.goto("/");
  const archive = await page
    .getByRole("link", { name: "Download examples", exact: true })
    .getAttribute("href");
  await page.getByRole("button", { name: "Toggle navigation" }).click();
  await page
    .getByRole("navigation")
    .getByRole("link", { name: "Examples" })
    .click();
  await expect(page).toHaveURL("/examples.html");
  const article = page.getByRole("article");
  await expect(
    article.getByRole("link", { name: "Download examples" })
  ).toHaveAttribute("href", archive);
  await expect(
    article.getByRole("link", { name: "Try the offline inspector" })
  ).toHaveAttribute("href", "inspect-demo.html");
  await expect(article.locator('a[href="start.html"]')).toBeVisible();
  await expect(
    article.locator('a[href="browser.html#try-it-locally"]')
  ).toBeVisible();
  await expect(
    article.locator(
      'a[href="https://github.com/mstuart/blood-spider/blob/main/examples/product.json"]'
    )
  ).toBeVisible();
});

test("keyboard search opens an example step under a nested site path", async ({
  baseURL,
  page,
}) => {
  const root = new URL("/preview/", baseURL);
  await page.route("**/preview/*", async (route) => {
    const url = new URL(route.request().url());
    const file = url.pathname.slice(root.pathname.length);
    if (!flatFile.test(file) || file.startsWith(".")) {
      await route.abort();
      return;
    }
    const path = fileURLToPath(new URL(`../dist/${file}`, import.meta.url));
    await route.fulfill({ path });
  });
  await page.setViewportSize({ width: 320, height: 760 });
  await page.goto(new URL("index.html", root).href);
  await page.keyboard.press("/");
  const input = page.getByRole("searchbox");
  await input.fill("examples");
  await expect(page.locator("#results a").first()).toHaveAttribute(
    "href",
    "examples.html"
  );
  await input.fill("second selector");
  const result = page.locator('#results a[href^="examples.html#"]').first();
  await input.press("ArrowDown");
  await expect(result).toBeFocused();
  const target = new URL(await result.getAttribute("href"), root);
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(target.href);
  await expect(
    page.getByRole("heading", { level: 3, name: "second selector" })
  ).toBeInViewport();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    320
  );
});

test("focus leaves the phone menu on Tab and returns after search", async ({
  page,
}) => {
  await page.setViewportSize(mobile);
  await page.goto("/");
  const menu = page.getByRole("button", { name: "Toggle navigation" });
  const links = page.getByRole("navigation").getByRole("link");
  await menu.press("Enter");
  await expect(links.first()).toBeFocused();
  await links.last().press("Tab");
  await expect(page.getByRole("button", { name: "Search docs" })).toBeFocused();
  await expect(menu).toHaveAttribute("aria-expanded", "false");
  await menu.press("Space");
  await page.keyboard.press("/");
  await expect(page.getByRole("searchbox")).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(menu).toBeFocused();
  await expect(menu).toHaveAttribute("aria-expanded", "false");
});

test("the table of contents marks the section reached by keyboard", async ({
  page,
}) => {
  await page.goto("/guide.html");
  const toc = page.getByRole("complementary", { name: "On this page" });
  const current = toc.locator('[aria-current="location"]');
  const links = toc.getByRole("link");
  await links.first().press("Enter");
  await expect(current).toHaveAttribute(
    "href",
    await links.first().getAttribute("href")
  );
  await links.nth(1).press("Enter");
  const heading = page.locator("article h2").nth(1);
  await expect(heading).toBeFocused();
  await expect(current).toHaveAttribute(
    "href",
    `#${await heading.getAttribute("id")}`
  );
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
  await expect(page.locator('.jump [aria-current="location"]')).toHaveAttribute(
    "href",
    `#${anchor}`
  );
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
      const path = `dist/${route}`;
      expect(archive.equals(await readFile(path))).toBe(true);
      // A .gitignore can mention node_modules even when the directory is absent.
      const entries = execFileSync("unzip", ["-Z1", path], { encoding: "utf8" })
        .trim()
        .split("\n");
      expect(entries).toEqual(
        expect.arrayContaining([
          "LICENSE",
          "examples/README.md",
          "examples/bookshop/books.json",
          "examples/bookshop/index.html",
          "examples/bookshop/catalogue/page-2.html",
          "examples/changed.html",
          "examples/product.json",
        ])
      );
      expect(
        entries.some((entry) => entry.split("/").includes("node_modules"))
      ).toBe(false);
      for (const name of [
        "docs/build.mjs",
        "docs/files.json",
        "src/frontier.blood",
        "spider_ops/monitor.py",
        "benchmarks/field/results/field.json",
      ]) {
        expect(entries.includes(name)).toBe(label === "Download source");
      }
    })
  );
});

test("the overview and guide group every topic once and link back by task", async ({
  page,
}) => {
  const groups = page.locator(".guide-groups section");
  const readGroups = () =>
    groups.evaluateAll((sections) =>
      sections.map((section) => ({
        title: section.querySelector("h3").textContent,
        links: [...section.querySelectorAll(".index-link")].map(
          (link) => new URL(link.href).pathname
        ),
      }))
    );
  await page.goto("/");
  const directory = await readGroups();
  expect(directory.length).toBeGreaterThan(1);
  expect(directory.flatMap(({ links }) => links).sort()).toEqual(
    topics.toSorted()
  );
  await page.goto("/guide.html");
  await page.getByRole("link", { name: "Browse guides by task" }).click();
  await expect(page.locator("#more-guides")).toBeInViewport();
  expect(await readGroups()).toEqual(directory);
  await groups.locator('a[href="query.html"]').click();
  await page.locator("article .eyebrow a").click();
  await expect(page).toHaveURL("/guide.html#guides-fields");
  await expect(page.locator("#guides-fields")).toBeInViewport();
});

test("benchmark controls reproduce all published measurements", async ({
  page,
  request,
}) => {
  const source = await readFile(
    new URL("../../benchmarks/results.json", import.meta.url),
    "utf8"
  );
  const data = JSON.parse(source);
  expect(data.results).toHaveLength(18);
  const served = await request.get("/results.json");
  expect(await served.text()).toBe(source);
  await page.goto("/");
  await page
    .getByRole("navigation")
    .getByRole("link", { name: "Benchmarks" })
    .click();
  const metric = page.getByRole("combobox", { name: "Metric" });
  const cold = metric.locator('[value="cold_median_ms"]');
  await expect(cold).toBeDisabled();
  async function checkTimes(size, mode, key) {
    await metric.selectOption(key);
    const entries = data.results
      .filter((row) => row.size === size && row.mode === mode)
      .sort((a, b) => a[key] - b[key]);
    const active = page.locator("[data-series]:visible");
    await expect(active).toHaveCount(1);
    await expect(active.locator(".engine")).toHaveText(
      entries.map((row) => row.name)
    );
    await expect(active.locator(".duration")).toHaveText(
      entries.map((row) => `${row[key].toFixed(4)} ms`)
    );
  }
  await checkTimes(1000, "text", "median_ms");
  await checkTimes(1000, "text", "p95_ms");
  await page.getByRole("button", { name: "30 titles" }).press("Enter");
  await expect(cold).toBeEnabled();
  await checkTimes(30, "text", "p95_ms");
  await checkTimes(30, "text", "median_ms");
  await checkTimes(30, "text", "cold_median_ms");
  await page.setViewportSize({ width: 320, height: 850 });
  await page.getByRole("button", { name: "1,000 hrefs" }).click();
  await expect(cold).toBeDisabled();
  await expect(metric).toHaveValue("median_ms");
  await checkTimes(1000, "href", "median_ms");
  await checkTimes(1000, "href", "p95_ms");
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    320
  );
});

test("the loopback table reports independent medians for complete runs", async ({
  page,
  request,
}) => {
  const source = await readFile(
    new URL("../../benchmarks/crawl-results.json", import.meta.url),
    "utf8"
  );
  const data = JSON.parse(source);
  const published = await request.get("/crawl-results.json");
  expect(await published.text()).toBe(source);
  const rows = Object.entries(data.cold_ns)
    .map(([name, times]) => {
      expect(times).toHaveLength(data.trials);
      const sorted = times.toSorted((a, b) => a - b);
      return [name, sorted[Math.floor(sorted.length / 2)] / 1e6];
    })
    .sort((a, b) => a[1] - b[1]);
  expect(rows).toHaveLength(4);
  await page.setViewportSize({ width: 320, height: 800 });
  await page.goto("/benchmarks.html#crawl");
  const table = page.getByRole("table", {
    name: "Time per complete local crawl",
  });
  await expect(table.locator("tbody th")).toHaveText(
    rows.map(([name]) => name)
  );
  await expect(table.locator("tbody td")).toHaveText(
    rows.map(([, ms]) => ms.toFixed(3))
  );
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    320
  );
});

test("the HTTPS comparison shows all five configurations and verified raw medians", async ({
  page,
  request,
}) => {
  const data = await (await request.get("/spiders.json")).json();
  await page.setViewportSize({ width: 320, height: 800 });
  await page.goto("/benchmarks.html#https");
  const rows = page
    .getByRole("table", { name: "Sequential HTTPS crawls" })
    .locator("tbody tr");
  await expect(rows).toHaveCount(5);
  const cases = [
    "https-pool",
    "https-baseline-pool",
    "https-current",
    "https-baseline",
    "https-scrapling",
  ];
  await Promise.all(
    cases.map(async (key, i) => {
      const samples = data.samples[key];
      expect(samples).toHaveLength(11);
      const median = (field) =>
        samples.map((sample) => sample[field]).toSorted((a, b) => a - b)[5];
      await expect(rows.nth(i).locator("td")).toHaveText([
        (median("cold_ns") / 1e6).toFixed(3),
        (median("request_span_ns") / 1e6).toFixed(3),
        String(median("connections")),
      ]);
    })
  );
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    320
  );
});

test("accuracy counts and pipeline rates match the measured runs", async ({
  page,
  request,
}) => {
  const { runs } = await (await request.get("/departures.json")).json();
  const data = JSON.parse(
    await readFile(
      new URL("../../benchmarks/throughput/results.json", import.meta.url),
      "utf8"
    )
  );
  await page.goto("/benchmarks.html#accuracy");
  const rows = page
    .getByRole("table", { name: "Correct values by version" })
    .locator("tbody tr");
  await expect(rows).toHaveCount(5);
  await expect(rows.nth(1).locator("td")).toHaveText(["16", "12", "12"]);
  await Promise.all(
    [false, true].map(async (witness, index) => {
      const correct = [runs["spider 0.4.0"], runs["spider 0.5.0"]].map(
        (series) =>
          String(
            series.find(
              (run) => run.threshold === 75 && run.witness === witness
            ).counts.correct
          )
      );
      await expect(rows.nth(index + 3).locator("td")).toHaveText([
        "12",
        ...correct,
      ]);
    })
  );
  const workers = page
    .getByRole("table", { name: "Pipeline performance" })
    .locator("tbody tr");
  await expect(workers).toHaveCount(4);
  await Promise.all(
    ["one-shot-1", "persistent-1", "one-shot-4", "persistent-4"].map(
      async (key, index) => {
        const stats = data.summary[key];
        await expect(workers.nth(index).locator("td")).toHaveText([
          stats.seeds_per_s.toFixed(2),
          (stats.p95_ms / 1000).toFixed(2),
          (stats.median_peak_kib / 1024).toFixed(1),
        ]);
      }
    )
  );
});

test("the portable report includes every schedule and fits on a phone", async ({
  page,
}) => {
  await page.setViewportSize({ width: 320, height: 790 });
  await page.goto("/benchmarks.html");
  await page
    .getByRole("link", { name: "Read the offline report", exact: false })
    .click();
  await page.getByText("Compare all 16 outcomes").click();
  await expect(page.locator("#history details tbody tr")).toHaveCount(16);
  await expect(page.locator(".score")).toHaveCount(4);
  await expect(page.locator(".score").first()).toContainText(
    "12 correct · 0 wrong · 4 missing"
  );
  await expect(page.locator(".line")).toHaveCount(6);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    320
  );
});

for (const [button, source, split] of [
  ["First pass", "results", "test"],
  ["After review", "reviewed", "test"],
  ["All pages", "reviewed", "all"],
]) {
  test(`article comparison reproduces ${button}`, async ({ page }) => {
    await page.setViewportSize({ width: 320, height: 780 });
    await page.goto("/benchmarks.html#articles");
    const articles = page.getByRole("region", { name: "Article text" });
    const data = JSON.parse(
      await readFile(
        new URL(`../../benchmarks/articles/${source}.json`, import.meta.url),
        "utf8"
      )
    );
    const control = articles.getByRole("button", { name: button });
    await control.click();
    await expect(control).toHaveAttribute("aria-pressed", "true");
    const panel = articles.locator("[data-panel]:visible");
    await panel.locator("summary").click();
    const expected = Object.values({ ...data.live, ...data.archived })
      .map((entry) => entry.scores[split].f1)
      .sort((a, b) => b - a)
      .map((score) => score.toFixed(4));
    await expect(panel.locator("tbody tr td:first-of-type")).toHaveText(
      expected
    );
    await expect(panel.locator(".spider-score td").first()).toHaveText(
      data.live.article.scores[split].f1.toFixed(4)
    );
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth
      )
    ).toBe(true);
  });
}
