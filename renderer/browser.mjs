// Explicit live browser command. The separate render.mjs stays offline.
import { existsSync, readFileSync, statSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { check, fields, launch, newContext, number, perform, validate } from "./browser-runtime.mjs";
import { captureHtml, shadowModes } from "./browser-html.mjs";
import { network, resources, target } from "./browser-network.mjs";
import { loadState, saveState } from "./browser-session.mjs";

const MiB = 1024 * 1024;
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
    fields(page, ["url", "actions", "htmlPath", "screenshotPath", "includeHtml", "includeShadow"]);
    page.url = target(page.url, origin).href;
    if (page.actions === undefined) page.actions = [];
    check(Array.isArray(page.actions) && page.actions.length <= 32);
    page.actions.forEach((action) => validate(action, origin));
    check(page.includeHtml === undefined || typeof page.includeHtml === "boolean");
    check(page.includeShadow === undefined || shadowModes.includes(page.includeShadow));
    check(page.includeHtml !== false || (page.htmlPath === undefined && !page.includeShadow));
    if (page.htmlPath !== undefined) outputs.push(page.htmlPath);
    if (page.screenshotPath !== undefined) outputs.push(page.screenshotPath);
  }
  for (const name of outputs) {
    check(typeof name === "string" && name.trim() && !name.includes("\0") && !existsSync(name));
  }
  check(new Set(outputs.map((name) => resolve(name))).size === outputs.length);
  return { origin, timeoutMs, capture, block, pages, session };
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
    browser = await launch(plan.timeoutMs);
    controller.signal.throwIfAborted();
    const context = await newContext(browser, storageState);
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
          const snapshot = await perform(page, action, plan.origin, plan.timeoutMs);
          if (action.collect) (result.collections ??= []).push(snapshot);
          if (action.extract) (result.extractions ??= []).push(snapshot);
        }
        stage = "page capture failed or exceeded its size limit";
        result.url = target(page.url(), plan.origin).href;
        check(result.status);
        if (spec.screenshotPath) {
          const png = await page.screenshot({ type: "png" });
          files.push([spec.screenshotPath, png]);
          result.screenshotPath = spec.screenshotPath;
        }
        if (spec.includeHtml !== false) {
          const html = await captureHtml(page, spec.includeShadow);
          if (spec.htmlPath) {
            files.push([spec.htmlPath, html]);
            result.htmlPath = spec.htmlPath;
          } else result.html = html;
        }
        check(page.url() === result.url);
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
