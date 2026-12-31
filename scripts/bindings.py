"""Test all three clients and the VS Code extension against one built CLI."""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]

# Use the claimed status as the process exit code. The clients have to notice
# the inconsistent payload itself, even when the framing and exit code agree.
BAD_REPLIES = r"""
import json
import subprocess
import sys

if sys.argv[1:] == ["batch", "css", "a"]:
    page = json.load(sys.stdin)
    if page == "held-open":
        # The wrapper exits successfully, but the client cannot verify the
        # complete stream until a helper releases its inherited descriptors.
        subprocess.Popen([sys.executable, "-c", "import time; time.sleep(2)"])
        print('{"ok":true,"values":["first"]}')
        sys.exit(0)
    if page == "newline-flood":
        sys.stdout.write("\n" * 1048576)
        sys.exit(0)

if sys.argv[1:3] == ["batch", "extract"]:
    for line in sys.stdin:
        state = "recovered" if json.loads(line) == "changed" else "ok"
        row = dict(key="A", ok=True, data={"fare": 42}, status={"fare": state})
        print(json.dumps(dict(ok=True, rows=[row])), flush=True)
    sys.exit(0)

if sys.argv[1:] in (["batch", "collection"], ["batch", "collection", "--filter-controls"]):
    cases = {
        "overcount": (True, "North", 2, "main"),
        "undercount": (True, "North\n\nWest", 1, "document"),
        "region": (True, "North", 1, "sidebar"),
        "empty-ok": (True, "", 0, "document"),
        "nonempty-failed": (False, "North", 1, "main"),
        "empty-main": (False, "", 0, "main"),
        "empty-block": (True, "North\n\n", 2, "document"),
        "single-lf": (True, "North\nWest", 1, "main"),
    }
    ok, text, blocks, region = cases[json.load(sys.stdin)]
    print(json.dumps(dict(ok=ok, collection=dict(text=text, blocks=blocks, region=region))))
    sys.exit(0 if ok else 1)
sys.stdin.read()
print('{"ok":true,"values":[42]}')
"""


# Hand-written protocol cases. Refuse any other command shape. Each request
# contains a fixture name rather than a path, a URL, or executable content.
JSONLD_REPLIES = r"""
import json
import sys

args = sys.argv[1:]
if args not in (["batch", "jsonld"], ["batch", "jsonld", "--type", "Offer"]):
    sys.exit(2)

item = dict(script=1, pointer="/a~1b/~0", value={"@type": "Offer", "price": 9.25, "sku": "東京"})
issue = dict(script=1, reason="invalid_json")
good = dict(scripts=1, items=[item], issues=[])
partial = dict(scripts=2, items=[dict(item, script=2)], issues=[issue])
empty = dict(scripts=0, items=[], issues=[])
broken = {
    "count": dict(good, scripts=257),
    "pointer": dict(good, items=[dict(item, pointer="/a~2")]),
    "script": dict(good, items=[dict(item, script=0)]),
    "duplicate": dict(good, items=[item, item]),
    "value": dict(good, items=[dict(item, value=[])]),
    "conflict": dict(good, issues=[issue]),
    "reason": dict(partial, issues=[dict(issue, reason="unknown")]),
    "oversize": dict(good, items=[dict(item, pointer="/" + "é" * 2048)]),
    "extra": dict(good, unexpected=True),
}
failed = False
for line in sys.stdin:
    case = json.loads(line)
    if case == "missing":
        continue
    if case == "exact":
        # Keep this literal. Parsing and re-encoding would change numeric tokens.
        print('{"ok":true,"jsonld":{"scripts":1,"items":[{"script":1,"pointer":"",'
              '"value":{"@type":"Offer","sku":123456789012345678901234567890,'
              '"price":1.23456789012345678900,"quoted":"1.23456789012345678900",'
              '"nested":[1e400,1e-400,-0,{"$serde_json::private::RawValue":"false"}]}}],'
              '"issues":[]}}', flush=True)
        continue
    if case == "limit":
        reply = {"ok": False, "error": "limit"}
    elif case == "partial":
        reply = {"ok": False, "jsonld": partial}
    elif case == "empty":
        reply = {"ok": False, "jsonld": empty}
    elif case == "status":
        reply = {"ok": True, "jsonld": partial}
    elif case in broken:
        report = broken[case]
        reply = {"ok": not report["issues"], "jsonld": report}
    elif case == "unsafe":
        reply = {"ok": True, "jsonld": dict(good, items=[dict(item, value={"codes": [2**53 + 1]})])}
    elif case == "after-failure" and failed:
        # Only the worker that saw the earlier rejection can answer this.
        reply = {"ok": True, "jsonld": good}
    elif case == "wrong-exit":
        reply = {"ok": True, "jsonld": good}
        failed = True
    elif case == "good" and args[2:] == ["--type", "Offer"]:
        reply = {"ok": True, "jsonld": good}
    elif case == "root" and len(args) == 2:
        reply = {"ok": True, "jsonld": dict(good, items=[dict(item, pointer="")])}
    else:
        sys.exit(2)
    print(json.dumps(reply), flush=True)
    failed |= not reply["ok"]
sys.exit(int(failed))
"""


def fixture(folder, name, body):
    script = folder / name
    script.write_text("#!/usr/bin/env python3\n" + body + "\n", encoding="utf-8")
    script.chmod(0o700)
    return str(script)


def test(binary, folder):
    env = {
        **os.environ,
        "SPIDER_BIN": str(binary),
        "SPIDER_JSONLD_BIN": fixture(folder, "jsonld spider", JSONLD_REPLIES),
        "SPIDER_BAD_BIN": fixture(folder, "bad spider", BAD_REPLIES),
        "SPIDER_SLOW_BIN": fixture(
            folder, "slow spider", "import time\ntime.sleep(10)"
        ),
    }

    def run(*args, cwd=ROOT):
        subprocess.run(args, env=env, cwd=cwd, check=True, timeout=300)

    run(sys.executable, "-B", "-m", "doctest", "blood_spider/__init__.py", cwd=ROOT / "bindings/python")
    run(
        sys.executable,
        "-B",
        "-m",
        "unittest",
        "discover",
        "-s",
        "tests",
        cwd=ROOT / "bindings/python",
    )
    run(
        "node",
        "--test",
        "bindings/javascript/client.test.js",
        "editors/vscode/test/inspector.test.js",
    )
    run("cargo", "test", "--locked", "--manifest-path", "bindings/rust/Cargo.toml")

    package = folder / "test.vsix"
    run(sys.executable, "editors/vscode/package.py", package)
    with ZipFile(package) as vsix:
        assert vsix.testzip() is None
        data = json.loads(vsix.read("extension/package.json"))
        manifest = ElementTree.fromstring(vsix.read("extension.vsixmanifest"))
        ElementTree.fromstring(vsix.read("[Content_Types].xml"))
        identity = manifest.find(".//{*}Identity")
        assert identity.get("Version") == data["version"]
        assert identity.get("Id") == data["name"]
        for item in manifest.findall(".//{*}Asset"):
            assert vsix.read(item.get("Path"))
        assert vsix.read("extension/" + data["main"].removeprefix("./"))
        assert vsix.read("extension/inspector.js")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    options = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        test(options.binary.resolve(strict=True), Path(temp))
    print("Python, Node.js, Rust and VS Code integration checks passed")
