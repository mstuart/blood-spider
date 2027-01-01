import { existsSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { check, fieldNamePattern, fields, launch, newContext, number, perform, validate } from "./browser-runtime.mjs";
import { apiNumber, waitApi } from "./browser-api.mjs";
import { captureHtml, shadowModes } from "./browser-html.mjs";
import { maxRequests, network, resources, target } from "./browser-network.mjs";
import { loadState, saveState } from "./browser-session.mjs";
import { checkValidation, validateHtml } from "./browser-validation.mjs";
import { nativeBinary } from "./native.mjs";

const MiB = 1024 * 1024;
const modes = ["auto", "http", "browser"];
const elapsed = (start) => Math.round(performance.now() - start);

export function exactOrigin(raw) {
  check(typeof raw === "string" && /^https?:\/\/[^/?#@]+\/?$/i.test(raw));
  return target(raw).origin;
}

function pathOnly(raw, origin) {
  check(typeof raw === "string" && raw.startsWith("/") && !raw.startsWith("//"));
  check(target(origin + raw, origin).pathname === raw);
}

function checkApiKeys(keys, max) {
  check(Array.isArray(keys));
  number(keys.length, max);
  check(keys.every((key) => typeof key === "string" && new RegExp(fieldNamePattern).test(key)));
}

function checkApi(api, origin) {
  check(Array.isArray(api));
  number(api.length, 16);
  for (const item of api) {
    fields(item, ["path", "fields", "query", "itemsPath"]);
    pathOnly(item.path, origin);
    if (item.query !== undefined) {
      check(item.query && typeof item.query === "object" && !Array.isArray(item.query));
      number(Object.keys(item.query).length, 16);
      for (const [name, value] of Object.entries(item.query)) {
        check(/^[A-Za-z0-9_.~-]{1,64}$/.test(name));
        check(typeof value === "string" && value.length <= 1024);
      }
    }
    if (item.itemsPath !== undefined) checkApiKeys(item.itemsPath, 8);
    checkApiKeys(item.fields, 16);
    check(new Set(item.fields).size === item.fields.length);
  }
  check(new Set(api.map((item) => item.path)).size === api.length);
}

function checkApiWait(action, api) {
  fields(action, ["waitApi", "field", "equals", "minResponses", "timeoutMs"]);
  const spec = api?.find((entry) => entry.path === action.waitApi);
  check(spec);
  const { field, equals, minResponses, timeoutMs } = action;
  // Navigation itself consumes at least one request.
  if (minResponses !== undefined) number(minResponses, maxRequests - 1);
  if (field !== undefined || equals !== undefined) {
    check(spec.fields.includes(field));
    check(typeof equals === "boolean" || apiNumber(equals) ||
      (typeof equals === "string" && equals.length <= 1024));
  }
  if (timeoutMs !== undefined) number(timeoutMs, 30000);
}

export function parsePlan(raw, approved) {
  check(raw.length <= MiB / 4);
  const plan = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(raw));
  fields(plan, ["pages", "timeoutMs", "block", "capture", "api", "session", "strategy", "rules",
    "resourceOrigins", "frames", "metrics"]);
  const { timeoutMs = 30000, block = ["media"], capture = "off", pages, api, session = {},
    strategy = "browser", rules = [], resourceOrigins = [], frames = false, metrics = false } = plan;
  number(timeoutMs, 120000);
  check(Array.isArray(block) && block.every((type) => resources.includes(type)));
  check(["off", "metadata", "text", "api"].includes(capture));
  check(typeof frames === "boolean" && typeof metrics === "boolean");
  check(Array.isArray(pages));
  number(pages.length, 10);
  const origin = target(pages[0].url).origin;
  if (approved) check(approved.has(origin));
  if (capture === "api") checkApi(api, origin);
  else check(api === undefined);
  check(Array.isArray(resourceOrigins) && resourceOrigins.length <= 8);
  const assets = resourceOrigins.map(exactOrigin);
  check(new Set([origin, ...assets]).size === assets.length + 1);
  if (approved) check(assets.every((host) => approved.has(host)));
  check(modes.includes(strategy) && Array.isArray(rules) && rules.length <= 32);
  for (const rule of rules) {
    fields(rule, ["pathPrefix", "strategy"]);
    pathOnly(rule.pathPrefix, origin);
    check(modes.includes(rule.strategy));
  }
  const outputs = [];
  fields(session, ["loadPath", "savePath", "require"]);
  if (session.savePath !== undefined) outputs.push(session.savePath);
  if (session.loadPath !== undefined) check(typeof session.loadPath === "string");
  if (session.require !== undefined) {
    check(session.loadPath && session.require.wait);
    validate(session.require, origin);
    check(!session.require.state || ["attached", "visible"].includes(session.require.state));
  }
  for (const page of pages) {
    fields(page, ["url", "actions", "fallbackActions", "validate", "htmlPath", "screenshotPath",
      "includeHtml", "includeShadow"]);
    const url = target(page.url, origin);
    page.url = url.href;
    page.strategy = rules.find((rule) => url.pathname.startsWith(rule.pathPrefix))?.strategy ?? strategy;
    if (page.validate !== undefined) checkValidation(page.validate);
    if (page.strategy !== "browser") {
      check(page.validate && !Object.keys(session).length);
      check(page.screenshotPath === undefined && !page.includeShadow && page.actions === undefined);
    }
    if (page.strategy !== "auto") check(page.fallbackActions === undefined);
    if (page.actions === undefined) page.actions = page.fallbackActions ?? [];
    check(page.fallbackActions !== null && Array.isArray(page.actions) && page.actions.length <= 32);
    for (const action of page.actions) {
      if (action?.waitApi !== undefined) checkApiWait(action, api);
      else validate(action, origin, frames);
    }
    check(page.includeHtml === undefined || typeof page.includeHtml === "boolean");
    check(page.includeShadow === undefined || shadowModes.includes(page.includeShadow));
    check(page.includeHtml !== false || (page.htmlPath === undefined && !page.includeShadow));
    if (page.htmlPath !== undefined) outputs.push(page.htmlPath);
    if (page.screenshotPath !== undefined) outputs.push(page.screenshotPath);
  }
  // A JSONL worker never lets an input line select local files.
  if (approved) check(outputs.length === 0 && session.loadPath === undefined);
  for (const name of outputs) {
    check(typeof name === "string" && name.trim() && !name.includes("\0") && !existsSync(name));
  }
  check(new Set(outputs.map((name) => resolve(name))).size === outputs.length);
  return { origin, timeoutMs, capture, api, block, pages, session, frames, resourceOrigins: assets,
    metrics: metrics || plan.strategy !== undefined || rules.length > 0 || Boolean(approved) };
}

// One exclusive lease at a time. Reuse only the process. Contexts, network
// state, deadlines and output buffers all belong to an individual plan.
export class BrowserSlot {
  async acquire(timeout) {
    if (!this.browser?.isConnected() || this.uses >= 50) {
      await this.close();
      this.browser = await launch(timeout);
      this.uses = 0;
    }
    this.uses++;
    return this.browser;
  }

  async close() {
    const browser = this.browser;
    this.browser = undefined;
    if (browser) this.closing = browser.close().catch(() => {});
    await this.closing;
  }
}

async function runActions(page, spec, plan, result, transport, eligible, stage) {
  const cursors = new Map();
  for (const [i, action] of spec.actions.entries()) {
    try {
      if (action.waitApi) {
        await waitApi(page, action, plan.origin, result.network, eligible, cursors);
        continue;
      }
      // Let initial data enable the control before arming the next wait.
      // Use the usual frame and origin checks. The actual interaction still
      // runs once and can finish its request before Playwright returns.
      if (plan.api && !action.wait && !action.waitMs && !action.load && !action.extract) {
        const control = action.click ?? action.type ?? action.check ?? action.select;
        if (control && spec.actions.slice(i + 1).some((later) => later.waitApi)) {
          for (const state of ["visible", "enabled"]) {
            await perform(page, { wait: control, state, frame: action.frame }, plan.origin, plan.timeoutMs);
          }
        }
        eligible = transport.apiCheckpoint();
      }
      const snapshot = await perform(page, action, plan.origin, plan.timeoutMs);
      if (action.collect) (result.collections ??= []).push(snapshot);
      if (action.extract) (result.extractions ??= []).push(snapshot);
    } catch (error) {
      // Native polling and Playwright both signal TimeoutError. Never
      // interpolate an exception message, selector or arbitrary plan key.
      const kind = ["collect", "wait", "waitApi"].find(key => Object.hasOwn(action, key));
      const reason = kind && error?.name === "TimeoutError" ? " (" + kind + " timeout)" : "";
      stage("action " + (i + 1) + " failed" + reason);
      throw error;
    }
  }
}

async function render(context, spec, plan, result, transport, stop, files, stage) {
  const page = await context.newPage();
  page.setDefaultTimeout(plan.timeoutMs);
  page.on("pageerror", () => { result.scriptErrors++; });
  const cancel = await transport.intercept(page, result, stop);
  try {
    const eligible = transport.apiCheckpoint();
    await page.goto(spec.url, { waitUntil: "domcontentloaded" });
    if (plan.session.require) {
      stage("session check failed");
      await perform(page, plan.session.require, plan.origin, plan.timeoutMs);
    }
    await runActions(page, spec, plan, result, transport, eligible, stage);
    stage("capture failed or exceeded its size limit");
    result.url = target(page.url(), plan.origin).href;
    check(result.status);
    if (spec.screenshotPath) {
      const png = await page.screenshot({ type: "png" });
      files.push([spec.screenshotPath, png]);
      result.screenshotPath = spec.screenshotPath;
    }
    const html = spec.includeHtml !== false || spec.validate ? await captureHtml(page, spec.includeShadow) : undefined;
    check(page.url() === result.url);
    return html;
  } finally {
    cancel();
    await page.close().catch(() => {});
  }
}

export async function runPlan(plan, slot) {
  const start = performance.now();
  const controller = new AbortController();
  const { signal } = controller;
  let stage;
  const stop = (message) => {
    if (signal.aborted) return;
    controller.abort(message);
    void slot.close();
  };
  const deadline = setTimeout(() => stop("plan deadline exceeded"), plan.timeoutMs);
  const files = [];
  const pages = [];
  let jsonBytes = 0;
  let context;
  try {
    stage = "check the private session file and origin";
    const { loadPath, savePath } = plan.session;
    const storageState = loadPath === undefined ? undefined : loadState(loadPath, plan.origin);
    stage = "check the spider binary or set SPIDER_BIN to its absolute path";
    const binary = plan.pages.some((spec) => spec.validate) ? nativeBinary() : undefined;
    stage = "check robots.txt and the origin";
    const transport = await network(plan, signal);
    const metrics = { httpPages: 0, browserPages: 0, fallbacks: 0, launches: 0, reused: false };
    for (const spec of plan.pages) {
      const pageStart = performance.now();
      const pageStage = (message) => { stage = "page " + (pages.length + 1) + " " + message; };
      const result = { network: [], blocked: 0, scriptErrors: 0 };
      const timing = { strategy: spec.strategy, httpMs: 0, browserMs: 0 };
      let html;
      if (spec.strategy !== "browser") {
        pageStage("HTTP probe failed or exceeded its size limit");
        html = await transport.probe(spec.url, result);
        pageStage("native CSS validation failed");
        result.validation = await validateHtml(html, spec.validate, signal, binary);
        timing.httpMs = elapsed(pageStart);
        timing.httpMatched = result.validation.matched;
        if (result.validation.valid) {
          metrics.httpPages++;
          timing.engine = "http";
        } else {
          check(spec.strategy === "auto");
          metrics.fallbacks++;
          timing.fallback = "validation";
          delete result.status;
          delete result.url;
        }
      }
      if (!timing.engine) {
        const browserStart = performance.now();
        signal.throwIfAborted();
        if (!context) {
          stage = "check Chromium and its sandbox";
          const browser = await slot.acquire(plan.timeoutMs);
          signal.throwIfAborted();
          metrics.reused = slot.uses > 1;
          metrics.launches = metrics.reused ? 0 : 1;
          context = await newContext(browser, storageState);
        }
        pageStage("navigation failed");
        html = await render(context, spec, plan, result, transport, stop, files, pageStage);
        if (spec.validate) {
          pageStage("rendered CSS validation failed");
          result.validation = await validateHtml(html, spec.validate, signal, binary);
          check(result.validation.valid);
        }
        metrics.browserPages++;
        timing.browserMs = elapsed(browserStart);
        timing.engine = "browser";
      }
      if (plan.metrics) result.metrics = timing;
      if (spec.includeHtml !== false) {
        if (spec.htmlPath) {
          files.push([spec.htmlPath, html]);
          result.htmlPath = spec.htmlPath;
        } else result.html = html;
      }
      signal.throwIfAborted();
      jsonBytes += Buffer.byteLength(JSON.stringify(result));
      check(jsonBytes <= 8 * MiB);
      pages.push(result);
    }
    if (savePath) {
      stage = "could not capture browser state";
      files.push([savePath, await saveState(context, plan.origin)]);
    }
    await context?.close();
    signal.throwIfAborted();
    const report = { pages };
    if (plan.metrics) report.metrics = { ...metrics, ...transport.metrics, elapsedMs: elapsed(start) };
    const output = JSON.stringify(report) + "\n";
    check(Buffer.byteLength(output) <= 8 * MiB);
    stage = "could not create capture file";
    for (const [path, data] of files) writeFileSync(path, data, { flag: "wx", mode: 0o600 });
    return output;
  } catch {
    stop(stage);
    await slot.close();
    // Never propagate URLs, cookies, page content, selectors or Playwright logs.
    throw new Error(signal.reason);
  } finally {
    clearTimeout(deadline);
    controller.abort();
  }
}
