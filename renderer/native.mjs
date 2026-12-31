import { accessSync, constants, statSync } from "node:fs";
import { isAbsolute } from "node:path";
import { fileURLToPath } from "node:url";

// Only the operator can select the native child. Never resolve a relative
// override against the directory containing a plan or search PATH for it.
export function nativeBinary() {
  const local = process.platform === "win32" ? "../spider.exe" : "../spider";
  const path = process.env.SPIDER_BIN ?? fileURLToPath(new URL(local, import.meta.url));
  if (!isAbsolute(path) || !statSync(path).isFile()) throw new Error();
  accessSync(path, constants.X_OK);
  return path;
}
