// The Python driver sends the local fixture on stdin. Chromium stays offline.
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { launch, newContext, perform } from "../../renderer/browser-runtime.mjs";

const require = createRequire(new URL("../../renderer/package.json", import.meta.url));
const playwright = require("playwright-core/package.json").version;
const origin = "https://example.invalid";
const html = readFileSync(0, "utf8");
const browser = await launch(15000);
try {
  const page = await (await newContext(browser)).newPage();
  await page.route(origin + "/", (route) => route.fulfill({ body: html, contentType: "text/html" }));
  await page.goto(origin + "/");
  const cells = page.locator("i");
  const samples = [];
  for (let i = 0; i < 10; i++) {
    const text = await perform(page, { extract: "i" }, origin, 5000);
    const ticks = await perform(page, { extract: "i", attr: "data-tick" }, origin, 5000);
    if (text.truncated || ticks.truncated) throw new Error("Unexpected truncation");
    samples.push({
      spider: [text.values, ticks.values],
      playwright: [
        await cells.allTextContents(),
        await cells.evaluateAll((nodes) => nodes.map((node) => node.getAttribute("data-tick"))),
      ],
      html: await page.content(),
    });
    // Require a changing list even on a fast host.
    await page.waitForFunction((tick) => document.querySelector("i").dataset.tick !== tick,
      ticks.values[0], { timeout: 5000 });
  }
  process.stdout.write(JSON.stringify({ playwright, samples }));
} finally {
  await browser.close();
}
