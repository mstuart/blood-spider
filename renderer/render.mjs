// Render a captured document in a fresh, offline Chromium context. Never
// fetch the source URL: it supplies only the document's location.
import { existsSync } from "node:fs";
import { chromium } from "playwright-core";

const maxBytes = 2 * 1024 * 1024;
const policy = [
  "sandbox allow-scripts allow-same-origin",
  "default-src 'none'",
  "script-src 'unsafe-inline'",
  "style-src 'unsafe-inline'",
  "img-src data:",
  "base-uri 'none'",
  "form-action 'none'",
  "frame-ancestors 'none'",
].join("; ");

async function render({ html, url, timeout }) {
  if (typeof html !== "string" || Buffer.byteLength(html) > maxBytes ||
      typeof url !== "string" || url.length > 16384 ||
      !Number.isInteger(timeout) || timeout < 1 || timeout > 120000) {
    throw new Error("Invalid renderer input");
  }
  const target = /^https?:\/\//i.test(url) ? new URL(url) : new URL("https://fixture.invalid/");
  if (target.username || target.password) throw new Error("Unexpected credentials");
  target.hash = "";

  // Prefer an explicit browser or system Chromium. With neither installed,
  // let Playwright find its matching browser in the standard browser cache.
  const executablePath = process.env.CHROMIUM_PATH ||
    (existsSync("/usr/bin/chromium") ? "/usr/bin/chromium" : undefined);
  const browser = await chromium.launch({
    executablePath,
    chromiumSandbox: true,
    timeout,
    args: [
      "--disable-background-networking", "--disable-extensions",
      "--host-resolver-rules=MAP * ~NOTFOUND",
      "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
    ],
  });
  // Individual Playwright waits do not cover a script which never yields
  // control to the browser. Close the whole browser at the render deadline.
  const deadline = setTimeout(() => browser.close().catch(() => {}), timeout);
  try {
    const context = await browser.newContext({
      acceptDownloads: false, serviceWorkers: "block", offline: true,
    });
    const page = await context.newPage();
    page.setDefaultTimeout(timeout);
    let initial = true;
    let failed = false;
    page.on("pageerror", () => { failed = true; });
    page.on("dialog", (dialog) => dialog.dismiss().catch(() => {}));
    await context.routeWebSocket("**/*", (socket) => socket.close());
    await context.route("**/*", async (route) => {
      const req = route.request();
      if (initial && req.isNavigationRequest() && req.frame() === page.mainFrame() &&
          req.url() === target.href) {
        initial = false;
        await route.fulfill({
          status: 200, contentType: "text/html; charset=utf-8",
          headers: { "Content-Security-Policy": policy, "X-DNS-Prefetch-Control": "off" },
          body: html,
        });
      } else {
        if (req.isNavigationRequest()) failed = true;
        await route.abort();
      }
    });
    await page.goto(target.href, { waitUntil: "load" });
    // Async scripts opt in by leaving data-spider-pending="true" on <html>
    // until they have filled the DOM. Yield one frame for unhandled errors.
    await page.waitForFunction(() => document.documentElement.dataset.spiderPending !== "true");
    await page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => resolve())));
    const result = await page.content();
    if (failed || initial || page.url() !== target.href || Buffer.byteLength(result) > maxBytes) {
      throw new Error("The document did not render cleanly");
    }
    return result;
  } finally {
    clearTimeout(deadline);
    await browser.close();
  }
}

try {
  const chunks = [];
  let total = 0;
  for await (const chunk of process.stdin) {
    total += chunk.length;
    if (total > 16 * 1024 * 1024) throw new Error("Input too large");
    chunks.push(chunk);
  }
  const input = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(Buffer.concat(chunks)));
  process.stdout.write(await render(input));
} catch (error) {
  // Keep arbitrary exceptions from the page and captured HTML off stderr.
  process.stderr.write(`Renderer failed (${error.name}). Check Chromium, its sandbox and the page scripts.\n`);
  process.exitCode = 1;
}
