// Capture selected fields from completed, same-origin API calls. Keep the
// response's shape (one object, or a list of objects) without its other keys.
const limit = 512 * 1024;
export function apiRecord(url, type, response, mime, body, plans, remaining) {
  if (type !== "xhr" && type !== "fetch") return;
  const match = plans.find((entry) => entry.path === url.pathname);
  if (!match) return;
  const item = { url: url.origin + url.pathname, type, method: "GET", status: response.status };
  if (!response.ok || response.status === 206) return { ...item, omitted: "status" };
  if (!/^application\/(?:[\w.+-]+\+)?json$/.test(mime)) return { ...item, omitted: "type" };
  if (body.length > limit) return { ...item, omitted: "limit" };
  try {
    const data = JSON.parse(new TextDecoder("utf8", { fatal: true }).decode(body));
    const rows = Array.isArray(data) ? data : [data];
    if (rows.length > 1000) return { ...item, omitted: "limit" };
    const projected = rows.map((row) => {
      if (!row || typeof row !== "object" || Array.isArray(row)) throw new Error();
      return Object.fromEntries(match.fields.map((key) => {
        const value = Object.hasOwn(row, key) ? row[key] : null;
        if (value !== null && (typeof value === "object" ||
            (typeof value === "number" && !Number.isFinite(value)))) throw new Error();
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
