import assert from "node:assert/strict";
import { spawn, spawnSync } from "node:child_process";
import { once } from "node:events";
import { copyFileSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import test from "node:test";
import { pathToFileURL } from "node:url";

const targets = [
  ["linux", "x64", "linux-x86_64/spider"],
  ["linux", "arm64", "linux-arm64/spider"],
  ["darwin", "arm64", "macos-arm64/spider"],
  ["win32", "x64", "windows-x86_64/spider.exe"],
];
const current = targets.find(([os, cpu]) => os === process.platform && cpu === process.arch);
const skipStub = !current || process.platform === "win32";

function fixture(t) {
  const dir = mkdtempSync(join(tmpdir(), "spider npm "));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  for (const file of ["package.json", "binary.js", "cli.js", "index.js"]) {
    copyFileSync(new URL(file, import.meta.url), join(dir, file));
  }
  return dir;
}

function install(dir, path, source = "") {
  const file = join(dir, "native", path);
  mkdirSync(dirname(file), { recursive: true });
  writeFileSync(file, source, { mode: 0o755 });
  return file;
}

test("package selects the release executable for each Node platform", async t => {
  const dir = fixture(t);
  const { bundledBinary, defaultBinary } = await import(pathToFileURL(join(dir, "binary.js")));
  assert.equal(defaultBinary(), "spider");
  assert.throws(() => bundledBinary("darwin", "x64"), /No bundled Spider for darwin\/x64/);
  for (const [os, cpu, path] of targets) {
    assert.throws(() => bundledBinary(os, cpu), /Missing bundled executable/);
    const binary = install(dir, path);
    assert.equal(bundledBinary(os, cpu), binary);
  }
  if (current) assert.equal(defaultBinary(), join(dir, "native", current[2]));
});

test("SDK executable precedence and source checkout fallback", { skip: !current }, async t => {
  const dir = fixture(t);
  const { Spider } = await import(pathToFileURL(join(dir, "index.js")));
  const saved = process.env.SPIDER_BIN;
  t.after(() => {
    if (saved === undefined) delete process.env.SPIDER_BIN;
    else process.env.SPIDER_BIN = saved;
  });
  delete process.env.SPIDER_BIN;
  assert.equal(new Spider().binary, "spider");
  mkdirSync(join(dir, "native"));
  assert.throws(() => new Spider(), /Missing bundled executable/);
  const binary = install(dir, current[2]);
  assert.equal(new Spider().binary, binary);
  process.env.SPIDER_BIN = "configured";
  assert.equal(new Spider().binary, "configured");
  assert.equal(new Spider({ binary: "explicit" }).binary, "explicit");
});

test("launcher reports missing package files without looking up spider on PATH", { skip: !current }, t => {
  const result = spawnSync(process.execPath, [join(fixture(t), "cli.js")], { encoding: "utf8" });
  assert.equal(result.status, 1);
  assert.match(result.stderr, /^blood-spider: Missing bundled executable/);
});

test("launcher defaults to help and preserves arguments, stdio and status", { skip: skipStub }, t => {
  const dir = fixture(t);
  const cli = join(dir, "cli.js");
  install(dir, current[2], `#!/usr/bin/env node
    console.log(JSON.stringify(process.argv.slice(2)));
    process.stdin.pipe(process.stderr);
    process.exitCode = process.argv[2] === "--help" ? 0 : 23;
  `);
  const help = spawnSync(process.execPath, [cli], { encoding: "utf8", input: "" });
  assert.equal(help.status, 0, help.stderr);
  assert.deepEqual(JSON.parse(help.stdout), ["--help"]);
  const args = ["css", "with spaces", "", "$HOME", "x; y", "--", "'quoted'", "☕"];
  const result = spawnSync(process.execPath, [cli, ...args], { encoding: "utf8", input: "hello\n" });
  assert.equal(result.status, 23, result.stderr);
  assert.deepEqual(JSON.parse(result.stdout), args);
  assert.equal(result.stderr, "hello\n");
});

test("launcher forwards termination and mirrors the child's signal", { skip: skipStub }, async t => {
  const dir = fixture(t);
  install(dir, current[2], `#!/usr/bin/env node
    process.once("SIGTERM", () => process.kill(process.pid, "SIGINT"));
    console.log("ready");
    setTimeout(() => process.exit(1), 5000);
  `);
  const child = spawn(process.execPath, [join(dir, "cli.js")], { timeout: 10000 });
  const closed = once(child, "close");
  child.stdout.once("data", () => child.kill("SIGTERM"));
  assert.deepEqual(await closed, [null, "SIGINT"]);
});
