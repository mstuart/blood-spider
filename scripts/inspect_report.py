"""Check offline inspector output. Pass --update to refresh the documented example."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "docs/inspector/sample.json"
EXAMPLES = ROOT / "examples"


def run(binary, folder, update):
    target = folder / "report.html"

    def inspect(source, *args, status=0):
        result = subprocess.run([binary, "inspect", source, *args, "--output", target],
                                capture_output=True, timeout=10, cwd=folder)
        assert result.returncode == status, (result.returncode, result.stderr)
        assert not result.stdout
        raw = target.read_text()
        script, = re.findall(r"<script>(.*?)</script>", raw, re.S)
        digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
        assert f"script-src 'sha256-{digest}'" in raw and "default-src 'none'" in raw
        body, = re.findall('<script id="data" type="application/json">(.*?)</script>', raw, re.S)
        assert "<" not in body
        return json.loads(body)

    args = ["--baseline", EXAMPLES / "regression.json"]
    data = inspect(EXAMPLES / "changed.html", *args, status=1)
    standard = subprocess.run([binary, "extract", EXAMPLES / "changed.html", *args],
                              capture_output=True, timeout=10)
    assert standard.returncode == 1 and data["rows"] == json.loads(standard.stdout)
    assert data["rows"][0]["data"]["price"] is None
    if update:
        SAMPLE.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    assert json.loads(SAMPLE.read_text()) == data, "check the documentation example"
    row = inspect(EXAMPLES / "moved.html", *args, "--recover-at", "75")["rows"][0]
    assert row["checks"][2]["status"] == "recovered"
    bad = folder / "page.html"
    bad.write_text('<p></script><script>window.bad=true</script><img src="https://example.invalid/">')
    assert inspect(bad)["html"] == bad.read_text()
    assert inspect(bad, "--schema", EXAMPLES / "product.json", status=1)["notice"]
    assert inspect(bad, *args, status=1)["rows"] == []
    original = bad.read_text()
    for source, options in [(bad, ["--output", bad]), ("https://example.com", ["--output", target]),
                            (bad, []), (bad, ["--renderer", "file", "--output", target])]:
        p = subprocess.run([binary, "inspect", source, *options], cwd=folder, capture_output=True, timeout=10)
        assert p.returncode == 2
        assert bad.read_text() == original


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--update", action="store_true")
    options = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        run(options.binary.resolve(strict=True), Path(temp), options.update)
    print("Inspector report matches native extraction, fixture and script hash")
