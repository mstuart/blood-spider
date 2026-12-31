import { execFile } from "node:child_process";
import { fileURLToPath } from "node:url";
import { check, fields, number } from "./browser-runtime.mjs";

// Run exactly the same native extraction on the HTTP response and captured
// browser markup. HTML is a JSON string on stdin, never an input path or URL.
const binary = fileURLToPath(new URL("../spider", import.meta.url));

export function checkValidation(spec) {
  fields(spec, ["css", "minCount", "minLength", "contains"]);
  check(typeof spec.css === "string" && spec.css.trim() && spec.css.length <= 2048 && !spec.css.includes("\0"));
  if (spec.minCount !== undefined) number(spec.minCount, 1000);
  if (spec.minLength !== undefined) number(spec.minLength, 65536);
  if (spec.contains !== undefined) {
    check(typeof spec.contains === "string" && spec.contains.length > 0 && spec.contains.length <= 1024);
  }
}

export async function validateHtml(html, { css, minCount = 1, minLength = 1, contains = "" }, signal) {
  const input = JSON.stringify(html) + "\n";
  check(Buffer.byteLength(input) <= 4 * 1024 * 1024);
  signal.throwIfAborted();
  const output = await new Promise((resolve, reject) => {
    const child = execFile(binary, ["batch", "css", css], { signal, maxBuffer: 256 * 1024, killSignal: "SIGKILL" },
      (error, stdout) => error ? reject(error) : resolve(stdout));
    child.stdin.on("error", reject);
    child.stdin.end(input);
  });
  const { ok, values } = JSON.parse(output);
  check(ok && Array.isArray(values) && values.length <= 1000);
  const matched = values.filter((value) => value.trim().length >= minLength && value.includes(contains)).length;
  return { values, matched, valid: matched >= minCount };
}
