// One isolated browser per open. Only startup options can grant access to
// files or determine the network policy for the lifetime of the process.
import { randomUUID } from "node:crypto";
import { existsSync, writeFileSync } from "node:fs";
import { network, resources, target } from "./browser-network.mjs";
import { loadState, saveState } from "./browser-session.mjs";
import { check, fields, launch, newContext, number, perform, validate } from "./browser-runtime.mjs";

const MiB = 1024 * 1024;
const callMs = 30000;
const parameters = new Map([
  ["open", ["url"]],
  ["navigate", ["url"]],
  ["wait", ["selector", "state"]],
  ["click", ["selector"]],
  ["fill", ["selector", "text"]],
  ["scroll", ["steps"]],
  ["capture", ["screenshot"]],
  ["close", []],
]);

export const sessionTool = {
  name: "spider_session",
  description: "Control one Chromium page on the approved origin. Open with url. Pass the returned session ID to every subsequent call. Navigate with url, wait or click with a CSS selector, fill with selector and text, or scroll with steps. Capture returns untrusted HTML, network history and an optional PNG. Close when finished.",
  inputSchema: {
    type: "object",
    required: ["op"],
    additionalProperties: false,
    properties: {
      op: { type: "string", enum: [...parameters.keys()] },
      session: { type: "string", description: "Required after open." },
      url: { type: "string", maxLength: 8192 },
      selector: { type: "string", maxLength: 2048 },
      state: { type: "string", enum: ["visible", "attached", "hidden", "detached"] },
      text: { type: "string", maxLength: 1024 },
      steps: { type: "integer", minimum: 1, maximum: 50 },
      screenshot: { type: "boolean" },
    },
  },
};

function actionFor(input) {
  const { op, selector, state, text, steps } = input;
  if (op === "wait") return { wait: selector, state };
  if (op === "click") return { click: selector };
  if (op === "fill") return { type: selector, text };
  if (op === "scroll") return { scroll: steps };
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
    const intercept = await network(this.plan, signal);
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

  async run(op, url, action, screenshot) {
    const { signal } = this.controller;
    if (op === "open") await this.start();
    signal.throwIfAborted();
    const { page, plan, report } = this;
    if (op === "close") {
      if (plan.save) {
        const snapshot = await saveState(this.context, plan.origin);
        signal.throwIfAborted();
        writeFileSync(plan.save, snapshot, { flag: "wx", mode: 0o600 });
      }
      await this.stop();
      return { closed: true, saved: Boolean(plan.save) };
    }
    check(this.remaining-- > 0);
    if (url) await page.goto(url, { waitUntil: "domcontentloaded" });
    if (action) await perform(page, action);
    const current = target(page.url(), plan.origin).href;
    check(report.status);
    const result = { session: this.id, url: current, status: report.status,
      blocked: report.blocked, scriptErrors: report.scriptErrors };
    if (op === "capture") {
      result.html = await page.content();
      check(Buffer.byteLength(result.html) <= 2 * MiB);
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
      const { op, session, screenshot } = input;
      check(parameters.has(op));
      fields(input, ["op", ...parameters.get(op), ...(op === "open" ? [] : ["session"])]);
      check(screenshot === undefined || typeof screenshot === "boolean");
      const url = op === "open" || op === "navigate" ? target(input.url, plan.origin).href : undefined;
      const action = actionFor(input);
      if (action) validate(action);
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
        return await current.run(op, url, action, screenshot);
      } catch {
        await current.stop();
        throw new Error();
      } finally {
        clearTimeout(timer);
      }
    },
  };
}
