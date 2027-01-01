import { target } from "./browser-network.mjs";

const maxBytes = 256 * 1024;
export const maxMatches = 1000;
export const defaultStableMs = 200;
export const defaultRoundMs = 3000;

// Read all matches in one browser task. A framework can reuse a row or
// replace the entire list between two sequential locator reads.
async function sample(locator, { attr, keyAttr, fields, pageMarker, pageAttr, rowPageAttr, rowCountAttr, initialDocument }, take) {
  const columns = fields && Object.values(fields);
  const { values, truncated, marker, rowsReady } = await locator.evaluateAll((nodes, options) => {
    const { attr, keyAttr, columns, maxMatches, maxBytes, take } = options;
    // A history update preserves the document handle. A reload invalidates it.
    if ((options.pageMarker || options.initialDocument !== undefined) && options.initialDocument !== document) throw new Error();
    // Read the application's page ID and the rows in the same DOM task.
    let marker;
    let rowsReady = !options.rowPageAttr || nodes.length > 0;
    if (options.pageMarker) {
      const matches = document.querySelectorAll(options.pageMarker);
      if (matches.length === 1) {
        // A correct page ID on every visible row cannot detect rows that
        // have yet to arrive. Only an explicit "0" can authorize an empty
        // sample when rowPageAttr is also set.
        if (options.rowCountAttr) {
          rowsReady = matches[0].getAttribute(options.rowCountAttr) === String(nodes.length);
        }
        marker = options.pageAttr ? matches[0].getAttribute(options.pageAttr) : matches[0].textContent;
        if (marker != null && (typeof marker !== "string" || marker.length > 1024)) throw new Error();
      }
    }
    // Only extract may read a prefix. Stability and deduplication require
    // the entire list, including observations after a collect limit.
    const truncated = take !== undefined && nodes.length > take;
    if (truncated) nodes = nodes.slice(0, take);
    if (nodes.length > maxMatches) throw new Error();
    let chars = 0;
    function read(node, name) {
      if (!node) return null;
      const value = name ? node.getAttribute(name) : node.textContent;
      chars += value?.length ?? 0;
      if (chars > maxBytes) throw new Error();
      return value;
    }
    // Like a Playwright CSS locator, try light DOM first, then the host's
    // open root and descendant hosts in tree order. Keep one bounded walk
    // per row in this sample, never reusing roots across a list refresh.
    let visited = 0;
    function openRoots(row) {
      const roots = [];
      function visit(scope, depth) {
        const walker = document.createTreeWalker(scope, NodeFilter.SHOW_ELEMENT);
        for (let host = scope === row ? row : walker.nextNode(); host; host = walker.nextNode()) {
          if (++visited > 100000) throw new Error();
          const root = host.shadowRoot;
          if (!(root instanceof ShadowRoot) || root.mode !== "open" || root.host !== host) continue;
          if (depth >= 128) throw new Error();
          roots.push(root);
          visit(root, depth + 1);
        }
      }
      visit(row, 0);
      return roots;
    }
    // A pager can advance while some rows still belong to the previous
    // page. Check every row in this sample, including rows past the limit.
    const values = nodes.map((node) => {
      if (options.rowPageAttr && read(node, options.rowPageAttr) !== marker) rowsReady = false;
      if (!columns) return read(node, attr);
      const row = [read(node, keyAttr)];
      let roots;
      for (const field of columns) {
        let match;
        if (field.required && field.selector) {
          // Count the same candidates as the read, in the same DOM task.
          // A light match must not hide a second match in an open root.
          if (field.shadow) roots ??= openRoots(node);
          const scopes = field.shadow ? [node, ...roots] : [node];
          for (const scope of scopes) {
            const hits = scope.querySelectorAll(field.selector);
            if (!hits.length) continue;
            if (match || hits.length > 1) {
              match = null;
              break;
            }
            match = hits[0];
          }
        } else {
          match = field.selector ? node.querySelector(field.selector) : node;
        }
        if (!field.required && !match && field.shadow) {
          roots ??= openRoots(node);
          for (const root of roots) {
            match = root.querySelector(field.selector);
            if (match) break;
          }
        }
        // A recycled row can already have its next key while its label still
        // belongs to the previous item. Check the same node in this DOM task.
        if (field.matchKeyAttr && (!row[0]?.trim() || read(match, field.matchKeyAttr) !== row[0])) match = null;
        row.push(read(match, field.attr));
      }
      return row;
    });
    return { values, truncated, marker, rowsReady };
  }, { attr, keyAttr, columns, maxMatches, maxBytes, take, pageMarker, pageAttr, rowPageAttr, rowCountAttr, initialDocument });
  const cell = (value) => value === null || typeof value === "string";
  const valid = columns
    ? (row) => Array.isArray(row) && row.length === columns.length + 1 && row.every(cell)
    : cell;
  if (!Array.isArray(values) || values.length > (take ?? maxMatches) || !values.every(valid) ||
      typeof truncated !== "boolean" || (truncated && values.length !== take)) throw new Error();
  const key = JSON.stringify(pageMarker ? [marker, values] : values);
  // Extract historically budgets each JSON value separately. List waits
  // and collections budget the entire array, including its delimiters.
  const delimiters = take === undefined ? 0 : 2 + Math.max(0, values.length - 1);
  if (Buffer.byteLength(key) - delimiters > maxBytes) throw new Error();
  if (pageMarker && (!marker?.trim() || !rowsReady)) {
    return { values, key: undefined, truncated };
  }
  // Keep loading placeholders and ambiguous samples out of the history.
  // A required field can be absent only until the round deadline.
  if (columns && values.some(row => columns.some((field, i) =>
    field.required && !row[i + 1]?.trim()))) return { values, key: undefined, truncated };
  return { values, key, truncated, marker };
}

export async function extract(page, locator, action, origin) {
  const url = target(page.url(), origin).href;
  const { values, truncated } = await sample(locator, action, action.limit ?? 100);
  if (page.url() !== url) throw new Error();
  return { url, values, truncated };
}

const resetStability = Symbol();

// Wait for unchanged ordered values, not just a constant node count.
// Returning undefined from accept asks for another sample in this window.
async function settle(page, locator, options, accept, checkOwner) {
  const { stableMs = 0, timeoutMs } = options;
  const deadline = performance.now() + timeoutMs;
  let previous;
  let since;
  for (;;) {
    if (checkOwner) await checkOwner();
    const { values, key, marker } = await sample(locator, options);
    const now = performance.now();
    if (key !== previous) {
      previous = key;
      since = now;
    }
    if (key !== undefined && now - since >= stableMs) {
      const result = await accept(values, deadline, key, marker);
      if (result === resetStability) previous = undefined;
      else if (result !== undefined) return result;
    }
    if (now >= deadline) throw new DOMException("", "TimeoutError");
    await page.waitForTimeout(Math.max(0, Math.min(50, deadline - performance.now())));
  }
}

export async function waitForList(page, locator, options, checkOwner) {
  const deadline = performance.now() + options.timeoutMs;
  const min = options.minCount ?? 1;
  const enough = values => values.length >= min ? true : undefined;
  // Frame waits already track their document through the owner. A count
  // alone needs only one sample, so it cannot inherit a stability window.
  if (checkOwner || !options.stableMs) {
    await settle(page, locator, options, enough, checkOwner);
    // Collections need the last sample to report no progress, but a wait
    // cannot succeed if that sample finished after its deadline.
    if (performance.now() > deadline) throw new DOMException("", "TimeoutError");
    return;
  }
  while (performance.now() < deadline) {
    const initialDocument = await page.evaluateHandle(() => document);
    try {
      const timeoutMs = deadline - performance.now();
      if (timeoutMs <= 0) break;
      await settle(page, locator, { ...options, initialDocument, timeoutMs }, enough);
      if (performance.now() > deadline) break;
      return;
    } catch (error) {
      // A reload can interrupt evaluateAll itself. Retry only if the
      // document was replaced, starting a fresh stability window.
      if (error?.name === "TimeoutError" || page.isClosed()) throw error;
      if (await initialDocument.evaluate(doc => doc === document).catch(() => false)) throw error;
    } finally {
      await initialDocument.dispose();
    }
  }
  throw new DOMException("", "TimeoutError");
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

// Keep every distinct stable observation, including changes while waiting
// for a new key or for a load-more control to become available again.
function distinctValues(limit) {
  const seen = new Set();
  return (values) => {
    for (const value of values) {
      if (value !== null) seen.add(value);
      if (seen.size === limit) break;
    }
    return { values: [...seen] };
  };
}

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

// Both evaluateAll (pane matches, options) and evaluate (options) run this
// in one DOM task. Check the current geometry immediately before moving.
function advance(nodes, options) {
  if (!options) {
    options = nodes;
    nodes = null;
  }
  const { step, cursor, duplicate, capped } = options;
  const root = nodes ? nodes[0] : document.scrollingElement;
  if (!root?.isConnected || (nodes && (nodes.length !== 1 || !root.clientHeight))) throw new Error();
  const top = () => nodes ? root.scrollTop : window.scrollY;
  const before = top();
  if (cursor) {
    // Never transfer a step from a detached pane to its replacement.
    if (cursor.doc !== document || cursor.url !== location.href || (cursor.root && cursor.root !== root)) {
      throw new Error();
    }
    if (duplicate) {
      // A lazy loader can extend the list after the previous step hit
      // bottom. A shorter list can also clamp the offset back to the top.
      const height = nodes ? root.clientHeight : window.innerHeight;
      if (!cursor.moved || before <= cursor.before || before + height >= root.scrollHeight) return false;
      if (capped) return true;
    }
  }
  const view = nodes ? root : window;
  view.scrollTo({ top: step ? before + step : root.scrollHeight, behavior: "instant" });
  if (cursor) {
    cursor.root = root;
    cursor.before = before;
    cursor.moved = top() > before;
  }
  return true;
}

export async function collect(page, locator, action, origin) {
  const { loadMore, pageMarker, fields, limit = 100, maxRounds = 5,
    stableMs = defaultStableMs, timeoutMs = defaultRoundMs } = action;
  const button = loadMore && page.locator("css=" + loadMore);
  const container = action.scrollContainer && page.locator("css=" + action.scrollContainer);
  const url = target(page.url(), origin).href;
  const observe = fields ? keyedRows(fields, limit) : distinctValues(limit);
  let previous = { values: [] };
  let rounds = 0;
  let cursor;
  const noProgress = fields ? "no-new-keys" : "no-new-values";
  let navigated = false;
  const owner = page.page?.() ?? page;
  const observedFrame = owner === page ? page.mainFrame() : page;
  const onNavigation = (frame) => {
    if (pageMarker && frame === observedFrame) return; // The document handle guards this frame.
    if (frame === observedFrame || frame === owner.mainFrame()) navigated = true;
  };

  const options = { ...action, stableMs, timeoutMs };
  const seenPages = new Set();
  let currentMarker;
  // An unchanged list or disabled control can be temporary while a
  // request is in flight. Give both the full window before stopping.
  async function decide(values, deadline, key, marker) {
    if (pageMarker) {
      // Loading placeholders can last longer than stableMs. Do not record
      // anything until a previously unseen page has finished rendering.
      if (seenPages.has(marker)) return;
      currentMarker ??= marker;
      if (currentMarker !== marker) throw new Error();
    }
    const next = observe(values);
    const count = (next.rows ?? next.values).length;
    if (Buffer.byteLength(JSON.stringify(next.values ?? next)) > maxBytes) throw new Error();
    // A fresh marker is progress even across a page containing only duplicates.
    const advanced = pageMarker && rounds > 0 && values.some(value => value !== null);
    if (!advanced && count === (previous.rows ?? previous.values).length) {
      if (performance.now() < deadline) return;
      if (rounds && cursor) return { next, duplicate: true };
      return { next, stopReason: rounds ? noProgress : "empty" };
    }
    if (count === limit) return { next, stopReason: "limit" };
    if (rounds === maxRounds) return { next, stopReason: "max-rounds" };
    const stopReason = button ? await controlState(button, deadline) : undefined;
    if (stopReason && performance.now() < deadline) return;
    // A refresh can replace the rows and enable the control together,
    // between the list sample and Playwright's actionability checks.
    // Let the new rows settle before a click can replace them again.
    if (button && !stopReason && (await sample(locator, options)).key !== key) return resetStability;
    return { next, stopReason };
  }

  owner.on("framenavigated", onNavigation);
  try {
    if (pageMarker) options.initialDocument = await page.evaluateHandle(() => document);
    if (action.scrollBy) cursor = await page.evaluateHandle(url => ({ doc: document, url }), url);
    for (;;) {
      const { next, stopReason, duplicate } = await settle(page, locator, options, decide);
      // A control check can outlive the last list sample.
      if (stopReason && pageMarker && !await options.initialDocument.evaluate(doc => doc === document)) throw new Error();
      if (navigated || (!pageMarker && page.url() !== url)) throw new Error();
      const current = target(page.url(), origin).href;
      if (stopReason) return { url: current, ...next, rounds, stopReason };
      previous = next;
      if (pageMarker) {
        seenPages.add(currentMarker);
        currentMarker = undefined;
        // Bind the click to this document, even if the control disappears
        // and Playwright would otherwise retry it on a replacement page.
        const handle = await button.elementHandle({ timeout: timeoutMs });
        try {
          if (!await handle.evaluate((el, doc) => el.ownerDocument === doc, options.initialDocument)) throw new Error();
          await handle.click({ timeout: timeoutMs });
        } finally {
          await handle.dispose();
        }
      } else if (button) await button.click({ timeout: timeoutMs });
      else {
        const scroll = { step: action.scrollBy, cursor, duplicate, capped: rounds === maxRounds };
        const more = container
          ? await container.evaluateAll(advance, scroll)
          : await page.evaluate(advance, scroll);
        if (!more || scroll.capped) {
          return { url: current, ...next, rounds, stopReason: more ? "max-rounds" : noProgress };
        }
      }
      rounds++;
    }
  } finally {
    owner.off("framenavigated", onNavigation);
    await options.initialDocument?.dispose();
    await cursor?.dispose();
  }
}
