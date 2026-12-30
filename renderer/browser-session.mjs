import { closeSync, constants, fstatSync, openSync, readFileSync } from "node:fs";

const maxState = 1024 * 1024;

// Explicit local snapshots only. Pass Playwright the checked object, never
// the filename, so the file isn't reopened after ownership checks.
export function loadState(path, origin) {
  const fd = openSync(path, constants.O_RDONLY | constants.O_NOFOLLOW | constants.O_NONBLOCK);
  try {
    const file = fstatSync(fd);
    if (!file.isFile() || file.size > maxState || file.nlink !== 1 ||
        file.uid !== process.getuid() || (file.mode & 0o077)) throw new Error();
    const { origin: saved, cookies, origins } = JSON.parse(readFileSync(fd, "utf8"));
    if (origin !== saved || !Array.isArray(cookies) || !Array.isArray(origins) ||
        origins.length > 1 || origins.some((entry) => entry.origin !== origin) ||
        cookies.some((cookie) => cookie.domain !== new URL(origin).hostname ||
          cookie.url !== undefined || cookie.partitionKey !== undefined)) throw new Error();
    return { cookies, origins };
  } finally {
    closeSync(fd);
  }
}

export async function saveState(context, origin) {
  const { cookies, origins } = await context.storageState();
  const hostname = new URL(origin).hostname;
  const data = JSON.stringify({
    origin,
    cookies: cookies.filter((cookie) => cookie.domain === hostname && !cookie.partitionKey),
    origins: origins.filter((entry) => entry.origin === origin),
  });
  if (Buffer.byteLength(data) > maxState) throw new Error();
  return data;
}
