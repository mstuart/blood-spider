// Explicit live browser command. The separate render.mjs stays offline.
import { existsSync, readFileSync, statSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { chromium } from "playwright-core";
import { network, resources, target } from "./browser-network.mjs";
import { loadState, saveState } from "./browser-session.mjs";

const MiB = 1024 * 1024;
function check(condition) {
  if (!condition) throw new Error();
}

function fields(object, names) {
  check(object && typeof object === "object" && !Array.isArray(object) &&
    Object.keys(object).every((key) => names.includes(key)));
}

function number(value, max) {
  check(Number.isInteger(value) && value >= 1 && value <= max);
}

function validate(action) {
  const keys = ["wait", "click", "type", "scroll", "waitMs", "load"];
  const key = keys.find((name) => Object.hasOwn(action, name));
  check(key);
  fields(action, key === "type" ? [key, "text"] : key === "wait" ? [key, "state"] : [key]);
  if (key === "scroll") return number(action.scroll, 50);
  if (key === "waitMs") return number(action.waitMs, 5000);
  if (key === "load") return check(["load", "domcontentloaded", "networkidle"].includes(action.load));
  const selector = action[key];
  check(typeof selector === "string" && selector.trim() && selector.length <= 2048 && !selector.includes(">>"));
  if (key === "type") check(typeof action.text === "string" && action.text.length <= 1024);
  if (key === "wait" && action.state !== undefined) {
    check(["visible", "attached", "hidden", "detached"].includes(action.state));
  }
}

function readPlan(path) {
  const info = statSync(path);
  check(info.isFile() && info.size <= MiB / 4);
  const plan = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(readFileSync(path)));
  fields(plan, ["pages", "timeoutMs", "block", "capture", "session"]);
  const { timeoutMs = 30000, block = ["media"], capture = "off", pages } = plan;
  number(timeoutMs, 120000);
  check(Array.isArray(block) && block.every((type) => resources.includes(type)));
  check(["off", "metadata", "text"].includes(capture));
  check(Array.isArray(pages));
  number(pages.length, 10);
  const origin = target(pages[0].url).origin;
  const outputs = [];
  const { session = {} } = plan;
  fields(session, ["loadPath", "savePath"]);
  if (session.savePath !== undefined) outputs.push(session.savePath);
  if (session.loadPath !== undefined) check(typeof session.loadPath === "string");
  for (const page of pages) {
    fields(page, ["url", "actions", "htmlPath", "screenshotPath"]);
    page.url = target(page.url, origin).href;
    if (page.actions === undefined) page.actions = [];
    check(Array.isArray(page.actions) && page.actions.length <= 32);
    page.actions.forEach(validate);
    if (page.htmlPath !== undefined) outputs.push(page.htmlPath);
    if (page.screenshotPath !== undefined) outputs.push(page.screenshotPath);
  }
  for (const name of outputs) {
    check(typeof name === "string" && name.trim() && !name.includes("\0") && !existsSync(name));
  }
  check(new Set(outputs.map((name) => resolve(name))).size === outputs.length);
  return { origin, timeoutMs, capture, block, pages, session };
}

async function perform(page, action) {
  if (action.waitMs) return page.waitForTimeout(action.waitMs);
  if (action.load) return page.waitForLoadState(action.load);
  if (action.scroll) {
    for (let i = 0; i < action.scroll; i++) {
      await page.mouse.wheel(0, 600);
      await page.waitForTimeout(100);
    }
    return;
  }
  const locator = page.locator("css=" + (action.wait || action.click || action.type));
  if (action.wait) return locator.first().waitFor({ state: action.state || "visible" });
  if (action.click) return locator.click();
  await locator.fill(action.text);
}

let stage = "check the plan and choose new output paths";
async function run(plan) {
  let browser;
  const controller = new AbortController();
  const stop = (message) => {
    if (controller.signal.aborted) return;
    stage = message;
    controller.abort();
    browser?.close().catch(() => {});
  };
  const deadline = setTimeout(() => stop("plan deadline exceeded"), plan.timeoutMs);
  const files = [];
  const pages = [];
  let jsonBytes = 0;
  try {
    stage = "check the private session file and origin";
    const { loadPath, savePath } = plan.session;
    const storageState = loadPath === undefined ? undefined : loadState(loadPath, plan.origin);
    stage = "check robots.txt and the origin";
    const intercept = await network(plan, controller.signal);
    stage = "check Chromium and its sandbox";
    const executablePath = process.env.CHROMIUM_PATH ||
      (existsSync("/usr/bin/chromium") ? "/usr/bin/chromium" : undefined);
    browser = await chromium.launch({
      executablePath, chromiumSandbox: true, timeout: plan.timeoutMs,
      args: ["--disable-background-networking", "--disable-extensions",
        "--host-resolver-rules=MAP * ~NOTFOUND", "--force-webrtc-ip-handling-policy=disable_non_proxied_udp"],
    });
    controller.signal.throwIfAborted();
    const context = await browser.newContext({
      offline: true, acceptDownloads: false, serviceWorkers: "block", storageState,
    });
    await context.routeWebSocket("**/*", (socket) => socket.close());
    for (const spec of plan.pages) {
      const result = { network: [], blocked: 0, scriptErrors: 0 };
      stage = "page " + (pages.length + 1) + " navigation failed";
      const page = await context.newPage();
      page.setDefaultTimeout(plan.timeoutMs);
      page.on("pageerror", () => { result.scriptErrors++; });
      const cancel = await intercept(page, result, stop);
      try {
        await page.goto(spec.url, { waitUntil: "domcontentloaded" });
        for (const [i, action] of spec.actions.entries()) {
          stage = "page " + (pages.length + 1) + " action " + (i + 1) + " failed";
          await perform(page, action);
        }
        stage = "page capture failed or exceeded its size limit";
        result.url = target(page.url(), plan.origin).href;
        check(result.status);
        if (spec.screenshotPath) {
          const png = await page.screenshot({ type: "png" });
          files.push([spec.screenshotPath, png]);
          result.screenshotPath = spec.screenshotPath;
        }
        const html = await page.content();
        check(page.url() === result.url && Buffer.byteLength(html) <= 2 * MiB);
        if (spec.htmlPath) {
          files.push([spec.htmlPath, html]);
          result.htmlPath = spec.htmlPath;
        } else result.html = html;
      } finally {
        cancel();
        await page.close().catch(() => {});
      }
      controller.signal.throwIfAborted();
      jsonBytes += Buffer.byteLength(JSON.stringify(result));
      check(jsonBytes <= 8 * MiB);
      pages.push(result);
    }
    if (savePath) {
      stage = "could not capture browser state";
      files.push([savePath, await saveState(context, plan.origin)]);
    }
    controller.signal.throwIfAborted();
  } finally {
    clearTimeout(deadline);
    await browser?.close();
  }
  const output = JSON.stringify({ pages }) + "\n";
  check(Buffer.byteLength(output) <= 8 * MiB);
  stage = "could not create capture file";
  for (const [path, data] of files) writeFileSync(path, data, { flag: "wx", mode: 0o600 });
  process.stdout.write(output);
}

try {
  check(process.argv.length === 3);
  await run(readPlan(process.argv[2]));
} catch {
  // Omit URLs, cookies, page text, selectors and Playwright call logs.
  process.stderr.write("Browser capture failed. " + stage + ".\n");
  process.exitCode = 1;
}
