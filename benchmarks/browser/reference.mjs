// The runner supplies its own loopback fixture URLs. Never visit other sites.
import assert from "node:assert/strict";
import { chromium } from "playwright";

const [, , mode, ...urls] = process.argv;
assert(urls.length && urls.every((url) => /^http:\/\/127\.0\.0\.1:\d+\/(?:dynamic|static)\/\d+$/.test(url)));
const options = {
  executablePath: process.env.CHROMIUM_PATH || "/usr/bin/chromium",
  chromiumSandbox: true,
  args: ["--disable-background-networking", "--disable-extensions", "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"],
};
let launches = 0;
const pages = [];
async function read(page) {
  const heading = page.locator("h1.ready");
  await heading.waitFor({ state: "attached", timeout: 5000 });
  pages.push({ url: page.url(), values: await heading.allTextContents() });
}

if (mode === "playwright") {
  const browser = await chromium.launch(options);
  launches++;
  try {
    const context = await browser.newContext();
    for (const url of urls) {
      const page = await context.newPage();
      await page.goto(url, { waitUntil: "domcontentloaded" });
      await read(page);
      await page.close();
    }
  } finally {
    await browser.close();
  }
} else {
  assert.equal(mode, "crawlee");
  const { PlaywrightCrawler, playwrightBrowserPool } = await import("@crawlee/playwright");
  const browserPool = playwrightBrowserPool({
    launchContext: { launcher: chromium, launchOptions: options },
    useFingerprints: false,
    postLaunchHooks: [async () => { launches++; }],
  });
  const crawler = new PlaywrightCrawler({
    browserPool,
    maxConcurrency: 1,
    maxRequestRetries: 0,
    preNavigationHooks: [async ({ gotoOptions }) => { gotoOptions.waitUntil = "domcontentloaded"; }],
    requestHandler: async ({ page }) => read(page),
  });
  try {
    await crawler.run(urls);
  } finally {
    await crawler.destroy();
    await browserPool.destroy();
  }
}
process.stdout.write(JSON.stringify({ launches, pages }) + "\n");
