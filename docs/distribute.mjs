import { execFileSync } from "node:child_process";
import { existsSync } from "node:fs";
import {
  copyFile,
  mkdir,
  mkdtemp,
  readFile,
  rm,
  writeFile,
} from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

// The release ZIP carries its own file list so it can be rebuilt without Git.
const files = existsSync("../.git")
  ? execFileSync("git", ["ls-files", "-z"], { cwd: "..", encoding: "utf8" })
      .split("\0")
      .filter(Boolean)
  : JSON.parse(await readFile("files.json", "utf8"));

function zip(archive, entries, cwd = "..") {
  execFileSync(
    "zip",
    ["-q", "-X", "-MM", "-nw", "-y", archive, "--", ...entries],
    { cwd }
  );
}

const temp = await mkdtemp(join(tmpdir(), "spider-docs-"));
try {
  const source = join(temp, "source.zip");
  const examples = join(temp, "examples.zip");
  await mkdir(join(temp, "docs"));
  await writeFile(
    join(temp, "docs", "files.json"),
    `${JSON.stringify(files, null, 2)}\n`
  );
  zip(source, files);
  zip(source, ["docs/files.json"], temp);
  zip(examples, [
    "LICENSE",
    ...files.filter((file) => file.startsWith("examples/")),
  ]);
  await copyFile(source, "dist/blood-spider-0.59.0.zip");
  await copyFile(examples, "dist/blood-spider-examples-0.59.0.zip");
} finally {
  await rm(temp, { recursive: true, force: true });
}
