// Explicit live browser command. The separate render.mjs stays offline.
import { readFileSync, statSync } from "node:fs";
import { BrowserSlot, parsePlan, runPlan } from "./browser-plan.mjs";

const slot = new BrowserSlot();
let plan;
try {
  if (process.argv.length !== 3) throw new Error();
  const info = statSync(process.argv[2]);
  if (!info.isFile() || info.size > 256 * 1024) throw new Error();
  plan = parsePlan(readFileSync(process.argv[2]));
  process.stdout.write(await runPlan(plan, slot));
} catch (error) {
  const stage = plan ? error.message : "check the plan and choose new output paths";
  process.stderr.write("Browser capture failed. " + stage + ".\n");
  process.exitCode = 1;
} finally {
  await slot.close();
}
