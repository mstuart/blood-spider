"""Compare compact offline frames with single-page typed exports and recorded snapshots."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "benchmarks/associations"))
from fixtures import SCHEMAS, aria, fixtures, table

binary = Path(sys.argv[1]).resolve(strict=True)


def call(*args, data=b"", code=None):
    proc = subprocess.run([binary, *args], input=data, capture_output=True, timeout=20)
    assert proc.returncode in ((0, 1) if code is None else (code,)), (args, proc.returncode, proc.stderr)
    return proc


def compact(rows):
    return [
        dict(key=r["key"], ok=r["ok"], data=r["data"],
             status={f["name"]: f["status"] for f in r["checks"]})
        for r in rows
    ]


def frame(html):
    return json.dumps(html, ensure_ascii=False).encode() + b"\n"


def compare(folder, kind, before):
    schema = folder / f"{kind} plan.json"
    page = folder / f"{kind}.html"
    snapshot = folder / f"{kind}.json"
    schema.write_text(json.dumps(SCHEMAS[kind]), encoding="utf-8")
    page.write_text(before, encoding="utf-8")
    call("record", page, "--schema", schema, "--output", snapshot, code=0)
    original = snapshot.read_bytes()
    pages = [html for group, _, (html, _) in fixtures() if group == kind]
    for args in (["--schema", schema], ["--baseline", snapshot],
                 ["--baseline", snapshot, "--recover-at", "75"]):
        expected = []
        for html in pages:
            page.write_text(html, encoding="utf-8")
            single = call("extract", page, *args)
            expected.append(dict(ok=single.returncode == 0, rows=compact(json.loads(single.stdout))))
        wire = b"".join(map(frame, pages))
        interrupted = [dict(ok=False, error=name) for name in
                       ("invalid_utf8", "invalid_json", "expected_string", "no_rows", "invalid_key")]
        bad = b'"\xff"\n{\n{"path":"other.json"}\n' + frame(str(page)) + frame(before + before)
        batch = call("batch", "extract", *args, data=wire + bad + wire, code=1)
        assert batch.stdout.endswith(b"\n")
        assert [json.loads(line) for line in batch.stdout.splitlines()] == expected + interrupted + expected, args
        good = call("batch", "extract", *args, data=frame(before) * 3, code=0)
        assert good.stdout.splitlines() == [batch.stdout.splitlines()[0]] * 3
    assert snapshot.read_bytes() == original
    for args in ([], ["--schema", schema, "--recover-at", "75"], ["--baseline", schema],
                 ["--baseline", snapshot, "--recover-at", "74"], ["--baseline", snapshot, "--x", "88"],
                 ["--schema", schema, "--baseline", snapshot], ["--baseline", snapshot, "--recover-at", "101"]):
        assert not call("batch", "extract", *args, data=frame(before), code=2).stdout, args
    partial = call("batch", "extract", "--schema", schema, data=frame(before) + b'"unfinished', code=2)
    assert len(partial.stdout.splitlines()) == 1 and json.loads(partial.stdout)["ok"]


with TemporaryDirectory() as tmp:
    compare(Path(tmp), "aria", aria()[0])
    compare(Path(tmp), "table", table()[0])
    # Raw values fit their limits, but JSON escaping pushes this reply above 4 MiB.
    schema = Path(tmp) / "wide.json"
    schema.write_text(json.dumps(dict(rows="section", fields=[
        dict(name=f"field{i}", css="b") for i in range(20)
    ])))
    escaped = ("<section><b>" + '"' * 11000 + "</b></section>") * 12
    after = "<section><b>available</b></section>"
    first, second = call("batch", "extract", "--schema", schema,
                         data=frame(escaped) + frame(after), code=1).stdout.splitlines()
    assert json.loads(first) == dict(ok=False, error="limit")
    assert json.loads(second)["rows"][0]["data"]["field19"] == "available"
print("Batch extraction matched 96 single-page exports, isolated invalid frames and kept snapshots unchanged")
