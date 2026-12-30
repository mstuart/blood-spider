import { target } from "./browser-network.mjs";

const maxBytes = 256 * 1024;
export const maxMatches = 1000;
export const defaultStableMs = 200;
export const defaultRoundMs = 3000;

// Read all matches in one browser task. A framework can reuse a row or
// replace the entire list between two sequential locator reads.
async function sample(locator, attr) {
  const values = await locator.evaluateAll((nodes, { attr, maxMatches, maxBytes }) => {
    if (nodes.length > maxMatches) throw new Error();
    let chars = 0;
    return nodes.map((node) => {
      const value = attr ? node.getAttribute(attr) : node.textContent;
      chars += value?.length ?? 0;
      if (chars > maxBytes) throw new Error();
      return value;
    });
  }, { attr, maxMatches, maxBytes });
  if (!Array.isArray(values) || values.length > maxMatches ||
      !values.every((value) => value === null || typeof value === "string")) throw new Error();
  const key = JSON.stringify(values);
  if (Buffer.byteLength(key) > maxBytes) throw new Error();
  return { values, key };
}

// Wait for unchanged ordered values, not just a constant node count.
// Returning undefined from accept asks for another sample in this window.
async function settle(page, locator, { attr, stableMs = 0, timeoutMs }, accept) {
  const deadline = performance.now() + timeoutMs;
  let previous;
  let since;
  for (;;) {
    const { values, key } = await sample(locator, attr);
    const now = performance.now();
    if (key !== previous) {
      previous = key;
      since = now;
    }
    if (now - since >= stableMs) {
      const result = await accept(values, deadline);
      if (result !== undefined) return result;
    }
    if (now >= deadline) throw new Error();
    await page.waitForTimeout(Math.max(0, Math.min(50, deadline - performance.now())));
  }
}

export async function waitForList(page, locator, options) {
  const min = options.minCount ?? 1;
  await settle(page, locator, options, (values) => values.length >= min ? true : undefined);
}

async function controlState(button, deadline) {
  const count = await button.count();
  if (!count) return "control-missing";
  if (count > 1) throw new Error();
  if (!await button.isVisible()) return "control-hidden";
  // Allow the final state probe to complete even on the last sample.
  const timeout = Math.max(100, Math.ceil(deadline - performance.now()));
  if (!await button.isEnabled({ timeout })) return "control-disabled";
}

export async function collect(page, locator, action, origin) {
  const { loadMore, attr, limit = 100, maxRounds = 5,
    stableMs = defaultStableMs, timeoutMs = defaultRoundMs } = action;
  const button = loadMore && page.locator("css=" + loadMore);
  const url = target(page.url(), origin).href;
  let seen = new Set();
  let rounds = 0;
  let navigated = false;
  const onNavigation = (frame) => {
    if (frame === page.mainFrame()) navigated = true;
  };

  // An unchanged list or disabled control can be temporary while a
  // request is in flight. Give both the full window before stopping.
  async function decide(values, deadline) {
    const next = new Set(seen);
    for (const value of values) {
      if (value !== null) next.add(value);
      if (next.size === limit) break;
    }
    if (next.size === seen.size) {
      if (performance.now() < deadline) return;
      return { next, stopReason: rounds ? "no-new-values" : "empty" };
    }
    if (Buffer.byteLength(JSON.stringify([...next])) > maxBytes) throw new Error();
    if (next.size === limit) return { next, stopReason: "limit" };
    if (rounds === maxRounds) return { next, stopReason: "max-rounds" };
    const stopReason = button ? await controlState(button, deadline) : undefined;
    if (stopReason && performance.now() < deadline) return;
    return { next, stopReason };
  }

  page.on("framenavigated", onNavigation);
  try {
    for (;;) {
      const { next, stopReason } = await settle(page, locator, { attr, stableMs, timeoutMs }, decide);
      if (navigated || page.url() !== url) throw new Error();
      seen = next;
      if (stopReason) return { url, values: [...seen], rounds, stopReason };
      if (button) await button.click({ timeout: timeoutMs });
      else await page.evaluate(() => window.scrollTo({ top: document.scrollingElement.scrollHeight, behavior: "instant" }));
      rounds++;
    }
  } finally {
    page.off("framenavigated", onNavigation);
  }
}
