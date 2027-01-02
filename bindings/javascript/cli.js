#!/usr/bin/env node
import { spawn } from "node:child_process";
import { constants } from "node:os";
import { bundledBinary } from "./binary.js";

function fail(error) {
  console.error(`blood-spider: ${error.message}`);
  process.exitCode = 1;
}

function run(args) {
  const child = spawn(bundledBinary(), args.length ? args : ["--help"], { stdio: "inherit" });
  child.on("error", fail);

  // Windows shares console interrupts with the child. child.kill() there
  // would forcibly terminate it instead of letting it handle Ctrl+C.
  const signals = process.platform === "win32" ? [] : ["SIGINT", "SIGTERM", "SIGHUP", "SIGQUIT"];
  const forward = signal => child.kill(signal);
  for (const signal of signals) process.on(signal, forward);
  child.once("close", (code, signal) => {
    for (const name of signals) process.off(name, forward);
    if (signal) {
      process.exitCode = 128 + constants.signals[signal];
      if (process.platform !== "win32") process.kill(process.pid, signal);
    } else if (code >= 0) {
      process.exitCode = code;
    }
  });
}

try {
  run(process.argv.slice(2));
} catch (error) {
  fail(error);
}
