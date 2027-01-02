import { existsSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const native = fileURLToPath(new URL("./native/", import.meta.url));
const targets = {
  "linux-x64": "linux-x86_64/spider",
  "linux-arm64": "linux-arm64/spider",
  "darwin-arm64": "macos-arm64/spider",
  "win32-x64": "windows-x86_64/spider.exe",
};

export function bundledBinary(platform = process.platform, arch = process.arch) {
  const target = targets[`${platform}-${arch}`];
  if (!target) {
    throw new Error(`No bundled Spider for ${platform}/${arch}. Supported platforms are ${Object.keys(targets).join(", ")}.`);
  }
  const binary = join(native, target);
  if (!existsSync(binary)) {
    throw new Error(`Missing bundled executable ${binary}. Install the published blood-spider package.`);
  }
  return binary;
}

export function defaultBinary() {
  // A source checkout has no native directory. In a packaged install a PATH
  // lookup could resolve back to our own npm shim.
  return existsSync(native) ? bundledBinary() : "spider";
}
