import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const { rounds, trials } = JSON.parse(readFileSync(process.argv[2], "utf8"));
assert.equal(trials.length, rounds * 13);
const groups = Map.groupBy(trials, ({ workload, engine }) => workload + "/" + engine);
assert.equal(groups.size, 13);
const summary = [];
for (const [trial, rows] of groups) {
  assert.equal(rows.length, rounds);
  assert(rows.every((row) => row.verified === 6));
  const times = rows.map((row) => row.elapsedMs).sort((a, b) => a - b);
  const medianMs = (times[Math.floor((rounds - 1) / 2)] + times[Math.floor(rounds / 2)]) / 2;
  const counts = (key) => [...new Set(rows.map((row) => row[key]))].join(",");
  summary.push({ trial, medianMs, documents: counts("documents"), browserPages: counts("browserPages"),
    launches: counts("launches") });
}
console.table(summary);
