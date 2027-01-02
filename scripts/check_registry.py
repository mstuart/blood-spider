"""Install and exercise the local PyPI and npm release artifacts offline."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from package import VERSION

WINDOWS = os.name == "nt"
EXPECTED_VERSION = f"spider {VERSION}"
HTML = "<h1>Fern</h1>"


def check(work, directory):
    env = os.environ.copy()
    for name in ("SPIDER_BIN", "PYTHONPATH", "NODE_PATH"):
        env.pop(name, None)

    def run(*command, stdin=None, sdk=False):
        # SDKs must find their own native executable even without a CLI on PATH.
        return subprocess.check_output(
            command, input=stdin, cwd=work, encoding="utf-8", timeout=120,
            env={**env, "PATH": str(work)} if sdk else env,
        ).strip()

    def check_cli(exe):
        if run(exe, "--version") != EXPECTED_VERSION:
            raise ValueError(f"Unexpected version from {exe}")
        if "spider batch css SELECTOR" not in run(exe, "--help") or run(exe) != run(exe, "--help"):
            raise ValueError(f"Missing batch help from {exe}")
        reply = run(exe, "batch", "css", "h1", stdin=json.dumps(HTML) + "\n")
        if json.loads(reply) != {"ok": True, "values": ["Fern"]}:
            raise ValueError(f"Unexpected batch output from {exe}: {reply}")

    run(sys.executable, "-m", "venv", "venv")
    scripts = work / "venv" / ("Scripts" if WINDOWS else "bin")
    python = scripts / ("python.exe" if WINDOWS else "python")
    run(
        python, "-m", "pip", "install", "--no-index", "--find-links", directory,
        "--only-binary=:all:", f"blood-spider=={VERSION}",
    )
    for name in ("blood-spider", "spider"):
        check_cli(scripts / (name + ".exe" if WINDOWS else name))
    result = run(
        python, "-I", "-c",
        'import json, sys; from blood_spider import Spider; '
        'print(json.dumps(Spider().css(sys.stdin.read(), "h1")))',
        stdin=HTML, sdk=True,
    )
    if json.loads(result) != ["Fern"]:
        raise ValueError(f"Unexpected Python SDK output: {result}")
    print(f"Python {VERSION} CLI and SDK passed")

    npm = shutil.which("npm.cmd" if WINDOWS else "npm")
    node = shutil.which("node")
    if not npm or not node:
        raise RuntimeError("npm and Node.js are required")
    (work / "package.json").write_text('{"private":true}', encoding="utf-8")
    run(
        npm, "install", "--offline", "--ignore-scripts", "--no-audit", "--no-fund",
        directory / f"blood-spider-{VERSION}.tgz",
    )
    for name in ("blood-spider", "spider"):
        check_cli(work / "node_modules/.bin" / (name + ".cmd" if WINDOWS else name))
    # npm exec is the local, offline equivalent of npx blood-spider --version.
    if run(npm, "exec", "--offline", "--", "blood-spider", "--version") != EXPECTED_VERSION:
        raise ValueError("Unexpected version from npm exec")
    result = run(
        node, "--input-type=module", "-e",
        'import { readFileSync } from "node:fs"; import { Spider } from "blood-spider"; '
        'console.log(JSON.stringify(await new Spider().css(readFileSync(0, "utf8"), "h1")))',
        stdin=HTML, sdk=True,
    )
    if json.loads(result) != ["Fern"]:
        raise ValueError(f"Unexpected Node.js SDK output: {result}")
    print(f"npm {VERSION} CLI and SDK passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="directory with release wheels and npm tarball")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        check(Path(temp).resolve(), args.directory.resolve())
