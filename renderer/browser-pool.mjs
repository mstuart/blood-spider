// Trusted local JSON Lines input only. Pin origins at startup, forbid file
// access from jobs and cap pending work by reading only as slots free up.
import { once } from "node:events";
import { parseArgs } from "node:util";
import { BrowserSlot, exactOrigin, parsePlan, runPlan } from "./browser-plan.mjs";
import { check, number } from "./browser-runtime.mjs";

async function* lines() {
  let line = Buffer.alloc(0);
  for await (const chunk of process.stdin) {
    let start = 0;
    for (;;) {
      const end = chunk.indexOf(10, start);
      line = Buffer.concat([line, chunk.subarray(start, end < 0 ? chunk.length : end)]);
      check(line.length <= 256 * 1024);
      if (end < 0) break;
      yield line;
      line = Buffer.alloc(0);
      start = end + 1;
    }
  }
  check(!line.length);
}

async function write(line) {
  if (!process.stdout.write(line)) await once(process.stdout, "drain");
}

async function job(id, plan, slot) {
  let result;
  try {
    result = await runPlan(plan, slot);
  } catch (error) {
    return write(JSON.stringify({ id, ok: false, error: error.message }) + "\n");
  }
  await write('{"id":' + id + ',"ok":true,' + result.slice(1));
}

async function main() {
  const { values } = parseArgs({ options: {
    "browser-origin": { type: "string", multiple: true },
    workers: { type: "string", default: "1" },
  } });
  const size = Number(values.workers);
  number(size, 4);
  const allowed = new Set(values["browser-origin"].map(exactOrigin));
  number(allowed.size, 64);
  const slots = Array.from({ length: size }, () => new BrowserSlot());
  const running = new Set();
  const busy = new Set();
  let id = 0;
  try {
    for await (const line of lines()) {
      id++;
      let plan;
      try {
        plan = parsePlan(line, allowed);
      } catch {
        await write(JSON.stringify({ id, ok: false, error: "invalid or unauthorized plan" }) + "\n");
        continue;
      }
      const origins = [plan.origin, ...plan.resourceOrigins];
      // Don't overlap leases that might touch the same site.
      while (!slots.length || origins.some((origin) => busy.has(origin))) {
        await Promise.race(running);
      }
      origins.forEach((origin) => busy.add(origin));
      const slot = slots.pop();
      const task = job(id, plan, slot).finally(() => {
        running.delete(task);
        origins.forEach((origin) => busy.delete(origin));
        slots.push(slot);
      });
      running.add(task);
    }
  } finally {
    await Promise.allSettled(running);
    await Promise.all(slots.map((slot) => slot.close()));
  }
}

try {
  await main();
} catch {
  process.stderr.write("Browser pool failed. Check --browser-origin, --workers and JSON Lines framing.\n");
  process.exitCode = 1;
}
