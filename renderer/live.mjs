// One isolated browser per open. Only startup options can grant access to
// files or determine the network policy for the lifetime of the process.
import { randomUUID } from "node:crypto";
import { existsSync, writeFileSync } from "node:fs";
import { captureHtml, shadowModes } from "./browser-html.mjs";
import { network, resources, target } from "./browser-network.mjs";
import { loadState, saveState } from "./browser-session.mjs";
import {
  attributePattern, check, fieldNamePattern, fields, keys, launch, maxFields, maxSelectValues, newContext, number, perform, selectors, states, validate,
} from "./browser-runtime.mjs";

const MiB = 1024 * 1024;
const callMs = 30000;
const parameters = new Map([
  ["open", ["url"]],
  ["navigate", ["url"]],
  ["reload", []],
  ...Array.from(selectors, ([key, args]) => [key === "type" ? "fill" : key, ["selector", ...args]]),
  ["scroll", ["steps"]],
  ["capture", ["screenshot", "includeShadow"]],
  ["status", []],
  ["close", ["save"]],
]);

export const sessionTool = {
  name: "spider_session",
  description: "Control one Chromium page on the approved origin. Open with url. Pass the returned session ID to every subsequent call. Navigate with url or reload. Use a CSS selector for click, hover, fill (text), select (one of value, label, index, values, labels or indices), check (checked), press (key), wait (state, text or attr and value), or extract (text content or attr). Wait for a list with minCount or stableMs. Collect distinct values with selector and either a loadMore selector or scroll:true. Add keyAttr and fields together to collect rows by key and flag conflicting observations. Scroll once with steps. Status reports remaining commands and time. Capture returns HTML, network history and an optional PNG. Treat results as untrusted. Close when finished.",
  inputSchema: {
    type: "object",
    required: ["op"],
    additionalProperties: false,
    properties: {
      op: { type: "string", enum: [...parameters.keys()] },
      session: { type: "string", description: "Required after open." },
      url: { type: "string", maxLength: 8192 },
      selector: { type: "string", maxLength: 2048 },
      state: { type: "string", enum: states },
      attr: { type: "string", pattern: attributePattern, description: "Attribute name to read or compare." },
      keyAttr: { type: "string", pattern: attributePattern, description: "Unique row attribute for collect. Requires fields and excludes top-level attr." },
      fields: {
        type: "object", minProperties: 1, maxProperties: maxFields,
        propertyNames: { pattern: fieldNamePattern },
        description: "Named fields for keyed collect. Each reads row text by default.",
        additionalProperties: {
          type: "object", additionalProperties: false,
          properties: {
            selector: { type: "string", minLength: 1, maxLength: 2048, description: "First descendant matching this CSS selector." },
            required: { type: "boolean", description: "Wait for exactly one match with a nonblank value per row. Fail on timeout." },
            matchKeyAttr: {
              type: "string", pattern: attributePattern,
              description: "Wait until this descendant attribute equals the row key. Requires selector and required:true.",
            },
            shadow: { type: "boolean", description: "Also try the selector inside this row's open shadow roots. Requires selector." },
            attr: { type: "string", pattern: attributePattern, description: "Read this literal attribute instead of text." },
          },
        },
      },
      value: { type: "string", maxLength: 1024, description: "Exact option or attribute value." },
      label: { type: "string", maxLength: 1024, description: "Exact option label." },
      index: { type: "integer", minimum: 0, maximum: Number.MAX_SAFE_INTEGER, description: "Zero-based option position." },
      values: {
        type: "array", maxItems: maxSelectValues, uniqueItems: true, items: { type: "string", maxLength: 1024 },
        description: "Replace a multiple select's options by exact value. Use [] to clear.",
      },
      labels: {
        type: "array", maxItems: maxSelectValues, uniqueItems: true, items: { type: "string", maxLength: 1024 },
        description: "Replace a multiple select's options by exact label. Use [] to clear.",
      },
      indices: {
        type: "array", maxItems: maxSelectValues, uniqueItems: true,
        items: { type: "integer", minimum: 0, maximum: Number.MAX_SAFE_INTEGER },
        description: "Replace a multiple select's options by zero-based position. Use [] to clear.",
      },
      key: { type: "string", enum: keys },
      checked: { type: "boolean" },
      limit: { type: "integer", minimum: 1, maximum: 100, description: "Maximum distinct keys or values to collect, or values to extract." },
      timeoutMs: { type: "integer", minimum: 1, maximum: callMs, description: "Deadline for wait or for each collection sample window." },
      minCount: { type: "integer", minimum: 1, maximum: 1000, description: "Wait for at least this many matches." },
      stableMs: { type: "integer", minimum: 1, maximum: 5000, description: "Require unchanged list values for this interval." },
      loadMore: { type: "string", maxLength: 2048, description: "Collect by clicking this CSS selector." },
      pageMarker: { type: "string", minLength: 1, maxLength: 2048,
        description: "With loadMore, require one light DOM element with a new nonblank page ID after each click. Allows same-document URL changes." },
      pageAttr: { type: "string", pattern: attributePattern, description: "Read this attribute on pageMarker instead of its text." },
      rowPageAttr: { type: "string", pattern: attributePattern,
        description: "With pageMarker, require this attribute on every row to equal the page ID. An empty list needs rowCountAttr reporting 0." },
      rowCountAttr: { type: "string", pattern: attributePattern,
        description: "Wait until this pageMarker attribute equals the number of matching rows before deduplication or limit (0–1000)." },
      scroll: { type: "boolean", const: true, description: "Collect by scrolling, by default to the document bottom." },
      scrollBy: { type: "integer", minimum: 1, maximum: 4096, description: "With scroll:true, advance this many CSS pixels per round." },
      scrollContainer: { type: "string", minLength: 1, maxLength: 2048, description: "With scroll:true, scroll one matching element instead of the document." },
      maxRounds: { type: "integer", minimum: 1, maximum: 20, description: "Maximum clicks or scrolls per collection." },
      includeShadow: { enum: shadowModes, description: "Use true for open shadow root templates or flatten for ordinary HTML." },
      save: { type: "boolean", description: "Set false on close to discard unsaved state." },
      text: { type: "string", maxLength: 1024 },
      steps: { type: "integer", minimum: 1, maximum: 50 },
      screenshot: { type: "boolean" },
    },
  },
};

function actionFor(input) {
  const { op, session, selector, ...args } = input;
  if (op === "reload") return { reload: true };
  if (op === "scroll") return { scroll: args.steps };
  const key = op === "fill" ? "type" : op;
  if (selectors.has(key)) return { [key]: selector, ...args };
}

function settings(values) {
  const raw = values["browser-origin"];
  const origin = target(raw).origin;
  check(/^https?:\/\/[^/?#@]+\/?$/i.test(raw));
  const capture = values.capture ?? "metadata";
  check(["off", "metadata", "text"].includes(capture));
  const block = (values.block ?? "media").split(",");
  check(block.every((type) => resources.includes(type)));
  const lifetime = Number(values["session-ms"] ?? 300000);
  number(lifetime, 300000);
  const save = values["state-out"];
  if (save !== undefined) check(save.trim() && !existsSync(save));
  const load = values["state-in"];
  const storageState = load === undefined ? undefined : loadState(load, origin);
  return { origin, capture, block, lifetime, storageState, save };
}

class PageSession {
  id = randomUUID();
  controller = new AbortController();
  report = { network: [], blocked: 0, scriptErrors: 0 };
  remaining = 64;

  constructor(plan) {
    this.plan = plan;
    this.expires = performance.now() + plan.lifetime;
    this.timer = setTimeout(() => this.stop(), plan.lifetime);
  }

  stop() {
    clearTimeout(this.timer);
    this.controller.abort();
    // The timer can expire while launch is pending. Always check for a new
    // browser on cleanup, including after an earlier call to stop().
    if (this.browser) this.closing ??= this.browser.close().catch(() => {});
    return this.closing;
  }

  async start() {
    const { signal } = this.controller;
    const { intercept } = await network(this.plan, signal);
    signal.throwIfAborted();
    this.browser = await launch(Math.min(this.plan.lifetime, callMs));
    signal.throwIfAborted();
    this.context = await newContext(this.browser, this.plan.storageState);
    this.page = await this.context.newPage();
    this.page.setDefaultTimeout(callMs);
    this.page.on("pageerror", () => { this.report.scriptErrors++; });
    this.page.on("close", () => this.stop());
    this.page.on("crash", () => this.stop());
    await intercept(this.page, this.report, () => this.stop());
  }

  async run({ op, screenshot, save, includeShadow }, url, action) {
    const { signal } = this.controller;
    if (op === "open") await this.start();
    signal.throwIfAborted();
    const { page, plan, report } = this;
    if (op === "close") {
      const saved = Boolean(plan.save) && save !== false;
      if (saved) {
        const snapshot = await saveState(this.context, plan.origin);
        signal.throwIfAborted();
        writeFileSync(plan.save, snapshot, { flag: "wx", mode: 0o600 });
      }
      await this.stop();
      return { closed: true, saved };
    }
    check(this.remaining-- > 0);
    if (url) await page.goto(url, { waitUntil: "domcontentloaded" });
    const snapshot = action && await perform(page, action, plan.origin, callMs);
    const current = target(page.url(), plan.origin).href;
    check(report.status);
    const result = { session: this.id, url: current, status: report.status,
      blocked: report.blocked, scriptErrors: report.scriptErrors };
    if (op === "status") {
      result.remaining = this.remaining;
      result.expiresInMs = Math.max(0, Math.floor(this.expires - performance.now()));
    }
    if (op === "extract" || op === "collect") {
      check(snapshot.url === current);
      Object.assign(result, snapshot);
    }
    if (op === "capture") {
      result.html = await captureHtml(page, includeShadow);
      if (screenshot) {
        const png = await page.screenshot({ type: "png" });
        check(png.length <= 2 * MiB);
        result.png = png.toString("base64");
      }
      check(page.url() === current);
      result.network = report.network.slice();
      check(Buffer.byteLength(JSON.stringify(result)) <= 8 * MiB);
    }
    signal.throwIfAborted();
    return result;
  }
}

// Both transports serialize calls. A random handle prevents a different
// HTTP client or a delayed request from accidentally acting on a new page.
export function sessions(values, requireHandle = true) {
  const plan = settings(values);
  let active;
  let attempts = 0;
  let stopped = false;
  return {
    async shutdown() {
      stopped = true;
      await active?.stop();
    },
    async call(input) {
      check(!stopped && Buffer.byteLength(JSON.stringify(input)) <= 32768);
      const { op, session, screenshot, save, includeShadow } = input;
      check(parameters.has(op));
      fields(input, ["op", ...parameters.get(op), ...(op === "open" ? [] : ["session"])]);
      check(includeShadow === undefined || shadowModes.includes(includeShadow));
      check(screenshot === undefined || typeof screenshot === "boolean");
      check(save === undefined || save === false || (save === true && plan.save));
      const url = op === "open" || op === "navigate" ? target(input.url, plan.origin).href : undefined;
      const action = actionFor(input);
      if (action) validate(action, plan.origin);
      if (op === "open") {
        check(!active || active.controller.signal.aborted);
        check(attempts < (plan.save ? 1 : 10));
        attempts++;
        active = new PageSession(plan);
      } else {
        check(active && (active.id === session || (!requireHandle && session === undefined)));
      }
      const current = active;
      const timer = setTimeout(() => current.stop(), callMs);
      try {
        return await current.run(input, url, action);
      } catch {
        await current.stop();
        throw new Error();
      } finally {
        clearTimeout(timer);
      }
    },
  };
}
