import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { isMainThread, Worker, parentPort } from "node:worker_threads";

if (!isMainThread) {
  const { Readability } = await import("@mozilla/readability");
  const { JSDOM, VirtualConsole } = await import("jsdom");
  parentPort.on("message", ({ id, input }) => {
    let dom;
    let text = "";
    let failed = false;
    try {
      // Default jsdom settings disable scripts and subresources. No URL is set.
      dom = new JSDOM(input, { virtualConsole: new VirtualConsole() });
      text = new Readability(dom.window.document).parse()?.textContent ?? "";
      if (typeof text !== "string") throw new TypeError("Unexpected Readability output");
    } catch {
      text = "";
      failed = true;
    } finally {
      dom?.window.close();
    }
    parentPort.postMessage({ id, text, failed });
  });
} else {
  const [directory, destination, report] = process.argv.slice(2);
  if (!directory || !destination || !report) {
    throw new Error("Usage: node extract.mjs INPUT_DIRECTORY OUTPUT.json ISSUES.json");
  }
  const pages = 1018;
  const outputs = Array(pages);
  const issues = { failures: [], empty: [] };
  let next = 0;
  let completed = 0;
  // The parent reads files in order. Workers return the original index.
  function dispatch(worker) {
    if (next === pages) return worker.terminate();
    const id = next++;
    const input = readFileSync(join(directory, id + ".html"), "utf8");
    worker.postMessage({ id, input });
  }
  for (let i = 0; i < 4; i++) {
    const worker = new Worker(new URL(import.meta.url));
    worker.on("message", ({ id, text, failed }) => {
      if (failed) issues.failures.push(id);
      if (!text.trim()) issues.empty.push(id);
      outputs[id] = text;
      completed++;
      if (completed % 100 === 0) console.error("Processed", completed);
      dispatch(worker);
      if (completed === pages) {
        issues.failures.sort((a, b) => a - b);
        issues.empty.sort((a, b) => a - b);
        writeFileSync(destination, JSON.stringify(outputs) + "\n", { mode: 0o600 });
        writeFileSync(report, JSON.stringify(issues, null, 2) + "\n", { mode: 0o600 });
        console.log("Pages", pages, "failures", issues.failures.length, "empty", issues.empty.length);
      }
    });
    dispatch(worker);
  }
}
