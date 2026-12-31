import { target } from "./browser-network.mjs";

const maxBytes = 256 * 1024;
export const maxMatches = 1000;
export const defaultStableMs = 200;
export const defaultRoundMs = 3000;

// Read all matches in one browser task. A framework can reuse a row or
// replace the entire list between two sequential locator reads.
async function sample(locator, { attr, keyAttr, fields }) {
  const columns = fields && Object.values(fields);
  const values = await locator.evaluateAll((nodes, { attr, keyAttr, columns, maxMatches, maxBytes }) => {
    if (nodes.length > maxMatches) throw new Error();
    let chars = 0;
    function read(node, name) {
      if (!node) return null;
      const value = name ? node.getAttribute(name) : node.textContent;
      chars += value?.length ?? 0;
      if (chars > maxBytes) throw new Error();
      return value;
    }
    return nodes.map((node) => {
      if (!columns) return read(node, attr);
      const row = [read(node, keyAttr)];
      for (const field of columns) {
        row.push(read(field.selector ? node.querySelector(field.selector) : node, field.attr));
      }
      return row;
    });
  }, { attr, keyAttr, columns, maxMatches, maxBytes });
  const cell = (value) => value === null || typeof value === "string";
  const valid = columns
    ? (row) => Array.isArray(row) && row.length === columns.length + 1 && row.every(cell)
    : cell;
  if (!Array.isArray(values) || values.length > maxMatches || !values.every(valid)) throw new Error();
  const key = JSON.stringify(values);
  if (Buffer.byteLength(key) > maxBytes) throw new Error();
  return { values, key };
}

// Wait for unchanged ordered values, not just a constant node count.
// Returning undefined from accept asks for another sample in this window.
async function settle(page, locator, options, accept) {
  const { stableMs = 0, timeoutMs } = options;
  const deadline = performance.now() + timeoutMs;
  let previous;
  let since;
  for (;;) {
    const { values, key } = await sample(locator, options);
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

function distinctValues(previous, values, limit) {
  const next = new Set(previous);
  for (const value of values) {
    if (value !== null) next.add(value);
    if (next.size === limit) break;
  }
  return { values: [...next] };
}

// Keep every distinct stable observation, including changes while waiting
// for a new key or for a load-more control to become available again.
function keyedRows(fields, limit) {
  const names = Object.keys(fields);
  const rows = new Map();
  const observed = new Set();
  const conflicts = [];
  return (values) => {
    for (const cells of values) {
      const [key] = cells;
      if (!key?.trim()) throw new Error();
      const first = rows.get(key);
      if (!first && rows.size === limit) continue;
      const fingerprint = JSON.stringify(cells);
      if (observed.has(fingerprint)) continue;
      observed.add(fingerprint);
      const fields = Object.fromEntries(names.map((name, i) => [name, cells[i + 1]]));
      if (first) {
        if (conflicts.length === 100) throw new Error();
        first.conflicted = true;
        conflicts.push({ key, fields });
      } else {
        rows.set(key, { key, fields, conflicted: false });
      }
    }
    return { rows: [...rows.values()], conflicts };
  };
}

export async function collect(page, locator, action, origin) {
  const { loadMore, fields, limit = 100, maxRounds = 5,
    stableMs = defaultStableMs, timeoutMs = defaultRoundMs } = action;
  const button = loadMore && page.locator("css=" + loadMore);
  const url = target(page.url(), origin).href;
  const observe = fields && keyedRows(fields, limit);
  let previous = { values: [] };
  let rounds = 0;
  let navigated = false;
  const owner = page.page?.() ?? page;
  const observedFrame = owner === page ? page.mainFrame() : page;
  const onNavigation = (frame) => {
    if (frame === observedFrame || frame === owner.mainFrame()) navigated = true;
  };

  // An unchanged list or disabled control can be temporary while a
  // request is in flight. Give both the full window before stopping.
  async function decide(values, deadline) {
    const next = observe ? observe(values) : distinctValues(previous.values, values, limit);
    const count = (next.rows ?? next.values).length;
    if (Buffer.byteLength(JSON.stringify(next.values ?? next)) > maxBytes) throw new Error();
    if (count === (previous.rows ?? previous.values).length) {
      if (performance.now() < deadline) return;
      const reason = observe ? "no-new-keys" : "no-new-values";
      return { next, stopReason: rounds ? reason : "empty" };
    }
    if (count === limit) return { next, stopReason: "limit" };
    if (rounds === maxRounds) return { next, stopReason: "max-rounds" };
    const stopReason = button ? await controlState(button, deadline) : undefined;
    if (stopReason && performance.now() < deadline) return;
    return { next, stopReason };
  }

  owner.on("framenavigated", onNavigation);
  try {
    for (;;) {
      const { next, stopReason } = await settle(page, locator, { ...action, stableMs, timeoutMs }, decide);
      if (navigated || page.url() !== url) throw new Error();
      if (stopReason) return { url, ...next, rounds, stopReason };
      previous = next;
      if (button) await button.click({ timeout: timeoutMs });
      else await page.evaluate(() => window.scrollTo({ top: document.scrollingElement.scrollHeight, behavior: "instant" }));
      rounds++;
    }
  } finally {
    owner.off("framenavigated", onNavigation);
  }
}
