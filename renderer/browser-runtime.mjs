// Shared by one-shot browser plans and interactive sessions.
import { existsSync } from "node:fs";
import { collect, defaultStableMs, defaultRoundMs, extract, maxMatches, waitForList } from "./browser-collections.mjs";
import { target } from "./browser-network.mjs";

export function check(condition) {
  if (!condition) throw new Error();
}

export function fields(object, names) {
  check(object && typeof object === "object" && !Array.isArray(object) &&
    Object.keys(object).every((key) => names.includes(key)));
}

export function number(value, max) {
  check(Number.isInteger(value) && value >= 1 && value <= max);
}

export const states = ["visible", "attached", "hidden", "detached", "enabled", "disabled", "checked", "unchecked"];
export const keys = ["Enter", "Escape", "Tab", "ArrowDown", "ArrowUp", "ArrowLeft", "ArrowRight"];
export const attributePattern = "^[A-Za-z_:][A-Za-z0-9_.:-]{0,127}$";

export const maxFields = 16;
export const maxSelectValues = 16;
export const fieldNamePattern = "^(?!(?:constructor|prototype)$)[A-Za-z][A-Za-z0-9_]{0,63}$";

const selectBy = {
  value: "value", label: "label", index: "index",
  values: "value", labels: "label", indices: "index",
};

// Plan and session selectors share the same argument names and validation.
export const selectors = new Map([
  ["wait", ["state", "text", "attr", "value", "timeoutMs", "stableMs", "minCount"]],
  ["collect", ["attr", "keyAttr", "fields", "limit", "loadMore", "scroll", "scrollBy", "scrollContainer",
    "pageMarker", "pageAttr", "rowPageAttr", "rowCountAttr", "maxRounds", "stableMs", "timeoutMs"]],
  ["click", []], ["hover", []], ["type", ["text"]], ["press", ["key"]],
  ["select", Object.keys(selectBy)], ["check", ["checked"]], ["extract", ["attr", "limit"]],
]);

function checkSelector(selector) {
  check(typeof selector === "string" && selector.trim() && selector.length <= 2048 && !selector.includes(">>"));
}

function checkAttribute(attr) {
  check(typeof attr === "string" && new RegExp(attributePattern).test(attr));
}

function selection(action) {
  const keys = Object.keys(selectBy).filter(key => Object.hasOwn(action, key));
  check(keys.length === 1);
  const [key] = keys;
  const property = selectBy[key];
  const multiple = key !== property;
  const values = multiple ? action[key] : [action[key]];
  check(Array.isArray(values) && values.length <= maxSelectValues);
  check(values.every(item => property === "index"
    ? Number.isSafeInteger(item) && item >= 0
    : typeof item === "string" && item.length <= 1024));
  check(new Set(values).size === values.length);
  return { property, multiple, values };
}

function checkRow({ attr, keyAttr, fields: columns }) {
  check(attr === undefined);
  checkAttribute(keyAttr);
  check(columns && typeof columns === "object" && !Array.isArray(columns));
  number(Object.keys(columns).length, maxFields);
  for (const [name, column] of Object.entries(columns)) {
    check(new RegExp(fieldNamePattern).test(name));
    fields(column, ["selector", "attr", "shadow", "required", "matchKeyAttr"]);
    if (column.required !== undefined) check(typeof column.required === "boolean");
    if (column.selector !== undefined) checkSelector(column.selector);
    if (column.attr !== undefined) checkAttribute(column.attr);
    if (column.matchKeyAttr !== undefined) {
      check(column.required === true && column.selector !== undefined);
      checkAttribute(column.matchKeyAttr);
    }
    if (column.shadow !== undefined) check(typeof column.shadow === "boolean" && column.selector !== undefined);
  }
}

export function validate(action, origin, frames = false) {
  const key = [...selectors.keys(), "scroll", "waitMs", "load", "navigate", "reload"]
    .find((name) => Object.hasOwn(action, name));
  check(key);
  fields(action, [key, ...(selectors.get(key) ?? []), ...(frames && selectors.has(key) ? ["frame"] : [])]);
  if (action.frame !== undefined) checkSelector(action.frame);
  if (key === "navigate") return target(action.navigate, origin);
  if (key === "reload") return check(action.reload === true);
  if (key === "scroll") return number(action.scroll, 50);
  if (key === "waitMs") return number(action.waitMs, 5000);
  if (key === "load") return check(["load", "domcontentloaded", "networkidle"].includes(action.load));
  checkSelector(action[key]);
  const { attr, value, text, state, limit, timeoutMs, stableMs, minCount } = action;
  if (attr !== undefined) checkAttribute(attr);
  if (limit !== undefined) number(limit, 100);
  if (key === "type" || text !== undefined) check(typeof text === "string" && text.length <= 1024);
  if (key === "select") return selection(action);
  if (value !== undefined) check(typeof value === "string" && value.length <= 1024);
  if (key === "press") check(keys.includes(action.key));
  if (key === "check") check(typeof action.checked === "boolean");
  if (timeoutMs !== undefined) number(timeoutMs, 30000);
  if (stableMs !== undefined) number(stableMs, 5000);
  if (key === "collect") {
    if (action.keyAttr !== undefined || action.fields !== undefined) checkRow(action);
    check((action.loadMore !== undefined) !== (action.scroll !== undefined));
    if (action.loadMore !== undefined) {
      checkSelector(action.loadMore);
      if (action.pageMarker !== undefined) checkSelector(action.pageMarker);
      check(action.scrollBy === undefined && action.scrollContainer === undefined);
    } else {
      check(action.scroll === true && action.pageMarker === undefined);
      if (action.scrollBy !== undefined) number(action.scrollBy, 4096);
      if (action.scrollContainer !== undefined) checkSelector(action.scrollContainer);
    }
    for (const name of [action.pageAttr, action.rowPageAttr, action.rowCountAttr]) {
      if (name === undefined) continue;
      check(action.pageMarker);
      checkAttribute(name);
    }
    if (action.maxRounds !== undefined) number(action.maxRounds, 20);
    check((stableMs ?? defaultStableMs) < (timeoutMs ?? defaultRoundMs));
  }
  if (key === "wait") {
    if (minCount !== undefined) number(minCount, maxMatches);
    if (stableMs !== undefined && timeoutMs !== undefined) check(stableMs < timeoutMs);
    const list = stableMs !== undefined || minCount !== undefined;
    check([state, text, attr].filter((item) => item !== undefined).length <= (list ? 0 : 1));
    check((attr === undefined) === (value === undefined));
    if (text !== undefined) check(text.length > 0);
    if (state !== undefined) check(states.includes(state));
  }
}

// Re-resolve the first match on every poll. Applications may replace an
// entire component between a click and the arrival of its response.
async function waitFor(page, locator, { state, attr, text, value, timeoutMs }, defaultMs) {
  const timeout = timeoutMs ?? defaultMs;
  if (!attr && !text && !["enabled", "disabled", "checked", "unchecked"].includes(state)) {
    return locator.waitFor({ state: state ?? "visible", timeout });
  }
  const end = performance.now() + timeout;
  for (;;) {
    const remaining = end - performance.now();
    if (!(remaining > 0)) throw new DOMException("", "TimeoutError"); // Zero disables the timeout.
    const options = { timeout: Math.ceil(remaining) };
    if (attr) {
      if (await locator.getAttribute(attr, options) === value) return;
    } else if (text) {
      if ((await locator.textContent(options))?.includes(text)) return;
    } else if (state === "enabled" || state === "disabled") {
      if (await locator.isEnabled(options) === (state === "enabled")) return;
    } else if (await locator.isChecked(options) === (state === "checked")) return;
    await page.waitForTimeout(Math.max(0, Math.min(50, end - performance.now())));
  }
}

// Check every option and change the selection in one browser task. Playwright
// selectOption can silently apply a subset on single-selects and its reset
// can leave a literal value="undefined" selected on a multiple control.
async function selectOptions(page, locator, choice, timeout) {
  const deadline = performance.now() + timeout;
  for (;;) {
    const remaining = Math.ceil(deadline - performance.now());
    check(remaining > 0);
    const applied = await locator.evaluate((node, { property, multiple, values }) => {
      if (!node.isConnected) return false;
      // Preserve Playwright's support for targeting a control by its label.
      if (!multiple && !(node instanceof HTMLSelectElement)) node = node.closest("label")?.control;
      if (!(node instanceof HTMLSelectElement) || (multiple && !node.multiple)) throw new Error();
      const style = getComputedStyle(node);
      const box = node.getBoundingClientRect();
      if (style.visibility !== "visible" || style.interactivity === "inert" || !box.width || !box.height ||
          node.matches(":disabled") || node.closest('[inert], [aria-disabled="true" i]')) return false;
      const pending = new Set(values);
      const matches = [];
      for (let index = 0; pending.size && index < node.options.length; index++) {
        const option = node.options[index];
        if (!pending.delete(property === "index" ? index : option[property])) continue;
        if (option.matches(":disabled") || option.closest('[aria-disabled="true" i]')) return false;
        matches.push(option);
      }
      if (pending.size) return false;
      node.selectedIndex = -1;
      for (const option of matches) option.selected = true;
      node.dispatchEvent(new Event("input", { bubbles: true, composed: true }));
      node.dispatchEvent(new Event("change", { bubbles: true }));
      return true;
    }, choice, { timeout: remaining });
    if (applied === true) return;
    check(applied === false);
    await page.waitForTimeout(Math.max(0, Math.min(50, deadline - performance.now())));
  }
}

// A tab switch can move the selector to another iframe without detaching
// the first. Verify the owner before accepting a result from its frame.
// Re-resolve only read-only waits. An interaction may already have taken
// effect before detachment, and a collection may already have advanced.
async function inFrame(page, { frame: selector, ...action }, origin, defaultMs) {
  const waiting = action.wait !== undefined;
  const deadline = performance.now() + (action.timeoutMs ?? defaultMs);
  function remaining() {
    if (!waiting) return defaultMs;
    const timeout = Math.ceil(deadline - performance.now());
    if (!(timeout > 0)) throw new DOMException("", "TimeoutError");
    return timeout;
  }

  const owner = page.locator("css=" + selector);
  const changed = new Error("The selected frame changed");
  const list = waiting && (action.stableMs !== undefined || action.minCount !== undefined);
  // Slice only read-only single-element or navigation waits. Lists keep
  // their own stability clock, checking the owner on every sample.
  const probe = () => waiting ? Math.min(100, remaining()) : defaultMs;
  for (;;) {
    const handle = await owner.elementHandle({ timeout: remaining() });
    let frame, initialDocument;
    const stillSelected = () => owner.evaluateAll((nodes, { node, doc }) =>
      nodes.length === 1 && nodes[0] === node &&
      (doc === undefined || (doc !== null && node.contentDocument === doc)),
      { node: handle, doc: initialDocument });
    const checkOwner = async () => {
      if (!await stillSelected()) throw changed;
    };
    try {
      frame = await handle.contentFrame();
      // The owner itself can disappear between elementHandle and
      // contentFrame, before Playwright returns a Frame to check.
      if (!frame && waiting && !await handle.evaluate(node => node.isConnected)) continue;
      check(frame && frame.parentFrame() === page.mainFrame());
      await frame.waitForURL((url) => url.origin === origin && /^https?:$/.test(url.protocol),
        { waitUntil: "domcontentloaded", timeout: probe() });
      target(frame.url(), origin);
      // Reloads preserve both the owner and the Playwright Frame, even
      // when the new document initially shows identical placeholder rows.
      // Keep the reference in the parent so it survives a child reload.
      if (list) initialDocument = await handle.evaluateHandle(node => node.contentDocument);
      if (waiting) await checkOwner();
      const result = list
        ? await waitForList(frame, frame.locator("css=" + action.wait), { ...action, timeoutMs: remaining() }, checkOwner)
        : await perform(frame, waiting ? { ...action, timeoutMs: probe() } : action, origin, defaultMs);
      if (waiting) await checkOwner();
      check(!frame.isDetached());
      target(frame.url(), origin);
      if (waiting) remaining();
      return result;
    } catch (error) {
      if (!waiting || page.isClosed()) throw error;
      if (!frame?.isDetached() && error !== changed && error?.name !== "TimeoutError") {
        // A navigation can also interrupt the sample itself.
        if (!initialDocument || await stillSelected()) throw error;
      }
    } finally {
      await initialDocument?.dispose();
      await handle.dispose();
    }
  }
}

export async function perform(page, action, origin, defaultMs) {
  if (action.frame !== undefined) return inFrame(page, action, origin, defaultMs);
  if (action.navigate) {
    await page.goto(target(action.navigate, origin).href, { waitUntil: "domcontentloaded" });
    return;
  }
  if (action.reload) {
    target(page.url(), origin);
    await page.reload({ waitUntil: "domcontentloaded" });
    return;
  }
  if (action.waitMs) return page.waitForTimeout(action.waitMs);
  if (action.load) return page.waitForLoadState(action.load);
  if (action.scroll && !action.collect) {
    for (let i = 0; i < action.scroll; i++) {
      await page.mouse.wheel(0, 600);
      await page.waitForTimeout(100);
    }
    return;
  }
  const key = [...selectors.keys()].find((name) => Object.hasOwn(action, name));
  const locator = page.locator("css=" + action[key]);
  switch (key) {
    case "wait":
      if (action.stableMs !== undefined || action.minCount !== undefined) {
        return waitForList(page, locator, { ...action, timeoutMs: action.timeoutMs ?? defaultMs });
      }
      return waitFor(page, locator.first(), action, defaultMs);
    case "collect": return collect(page, locator, action, origin);
    case "extract": return extract(page, locator, action, origin);
    case "click": return locator.click();
    case "hover": return locator.hover();
    case "type": return locator.fill(action.text);
    case "press": return locator.press(action.key);
    case "check": return locator.setChecked(action.checked);
    case "select": return selectOptions(page, locator, selection(action), defaultMs);
    default: throw new Error();
  }
}

export async function launch(timeout) {
  const { chromium } = await import("playwright-core");
  const executablePath = process.env.CHROMIUM_PATH ||
    (existsSync("/usr/bin/chromium") ? "/usr/bin/chromium" : undefined);
  return chromium.launch({
    executablePath, chromiumSandbox: true, timeout,
    args: ["--disable-background-networking", "--disable-extensions",
      "--host-resolver-rules=MAP * ~NOTFOUND", "--force-webrtc-ip-handling-policy=disable_non_proxied_udp"],
  });
}

export async function newContext(browser, storageState) {
  const context = await browser.newContext({
    offline: true, acceptDownloads: false, serviceWorkers: "block", storageState,
  });
  await context.routeWebSocket("**/*", (socket) => socket.close());
  return context;
}
