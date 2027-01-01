// JSON.parse can round neighboring 64-bit identifiers to the same Number.
// Never publish or compare those rounded integers as if they were exact.
export function apiNumber(value) {
  return Number.isFinite(value) && (!Number.isInteger(value) || Number.isSafeInteger(value));
}

// Capture selected fields from completed, same-origin API calls. An explicit
// itemsPath selects an array. Otherwise preserve the root object's or array's shape.
const limit = 512 * 1024;
const isObject = (value) => value !== null && typeof value === "object" && !Array.isArray(value);

export function apiRecord(url, type, response, mime, body, plans, remaining) {
  if (type !== "xhr" && type !== "fetch") return;
  const match = plans.find((entry) => entry.path === url.pathname);
  if (!match) return;
  // Reject ambiguous requests before projecting fields or charging the
  // capture budget. Never copy query data into a record or wait cursor.
  if (match.query) {
    for (const [key, expected] of Object.entries(match.query)) {
      const values = url.searchParams.getAll(key);
      if (values.length !== 1 || values[0] !== expected) return;
    }
  }
  const item = { url: url.origin + url.pathname, type, method: "GET", status: response.status };
  if (!response.ok || response.status === 206) return { ...item, omitted: "status" };
  if (!/^application\/(?:[\w.+-]+\+)?json$/.test(mime)) return { ...item, omitted: "type" };
  if (body.length > limit) return { ...item, omitted: "limit" };
  try {
    let data = JSON.parse(new TextDecoder("utf8", { fatal: true }).decode(body));
    if (match.itemsPath !== undefined) {
      for (const key of match.itemsPath) {
        if (!isObject(data) || !Object.hasOwn(data, key)) throw new Error();
        data = data[key];
      }
      if (!Array.isArray(data)) throw new Error();
    }
    const rows = Array.isArray(data) ? data : [data];
    if (rows.length > 1000) return { ...item, omitted: "limit" };
    const projected = rows.map((row) => {
      if (!isObject(row)) throw new Error();
      return Object.fromEntries(match.fields.map((key) => {
        const value = Object.hasOwn(row, key) ? row[key] : null;
        if (value !== null && (typeof value === "object" ||
            (typeof value === "number" && !apiNumber(value)))) throw new Error();
        return [key, value];
      }));
    });
    const json = Array.isArray(data) ? projected : projected[0];
    if (Buffer.byteLength(JSON.stringify(json)) > Math.min(remaining, limit)) {
      return { ...item, omitted: "limit" };
    }
    return { ...item, json };
  } catch {
    return { ...item, omitted: "invalid" };
  }
}

// Each path advances independently through this tab's bounded network log.
// An omitted projection has no JSON and cannot satisfy a wait.
export async function waitApi(page, action, origin, records, eligible, cursors) {
  const { waitApi: path, field, equals, minResponses = 1, timeoutMs = 30000 } = action;
  const deadline = performance.now() + timeoutMs;
  let cursor = cursors.get(path) ?? 0;
  let matched = 0;
  for (;;) {
    while (cursor < records.length) {
      const item = records[cursor++];
      if (item.url !== origin + path || item.json === undefined || !eligible(item, deadline)) continue;
      const rows = Array.isArray(item.json) ? item.json : [item.json];
      if (field !== undefined && !rows.some((row) => row[field] === equals)) continue;
      // A response counts once, regardless of the number of matching rows.
      // Leave later records available to the next wait on this path.
      if (++matched < minResponses) continue;
      cursors.set(path, cursor);
      return;
    }
    const remaining = deadline - performance.now();
    if (remaining <= 0) throw new DOMException("", "TimeoutError");
    await page.waitForTimeout(Math.min(50, remaining));
  }
}
