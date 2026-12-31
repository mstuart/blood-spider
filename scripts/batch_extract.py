"""Compare compact offline frames with single-page typed exports and recorded snapshots."""

from copy import deepcopy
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


def compare_keys(folder):
    # The key need not be the first field. Include a saved absence and fresh
    # values, plus a sparse current page against a much larger saved layout.
    schema, page, snapshot = [folder / name for name in ("rows.json", "rows.html", "saved.json")]
    schema.write_text(json.dumps(dict(rows="section", key="id", fields=[
        dict(name="fare", css="b", type="integer"),
        dict(name="id", css=":scope", attr="data-key"),
        dict(name="note", css="i", required=False),
    ])), encoding="utf-8")

    def row(i, fare=29, note=""):
        return f'<section data-key="r{i}"><b>{fare}</b>{note}</section>'

    before = "".join(row(i) for i in range(256))
    changed = "".join(row(i, 30, "<i>revised</i>" if i == 5 else "") for i in reversed(range(256)))
    page.write_text(before, encoding="utf-8")
    call("record", page, "--schema", schema, "--output", snapshot, code=0)
    original = snapshot.read_bytes()
    subset = row(255) + row(5, 30, "<i>revised</i>")
    replacement = before.replace('data-key="r5"', 'data-key="new"')
    for recovery in ([], ["--recover-at", "75"], ["--recover-at", "100"]):
        args = ["--baseline", snapshot, *recovery]
        pages = [changed, subset, replacement, row(1) * 2, row(500, "x" * 16385), before]
        batch = call("batch", "extract", *args, data=b"".join(map(frame, pages)), code=1)
        actual = [json.loads(line) for line in batch.stdout.splitlines()]
        assert len(actual) == len(pages)
        assert actual[3:5] == [dict(ok=False, error="invalid_key"), dict(ok=False, error="limit")]
        for i in (0, 5):
            page.write_text(pages[i], encoding="utf-8")
            single = call("extract", page, *args, code=0)
            assert actual[i] == dict(ok=True, rows=compact(json.loads(single.stdout)))

        # Strict batches allow other key sets. Recovery requires equality.
        if recovery:
            assert actual[1:3] == [dict(ok=False, error="invalid_key")] * 2
        else:
            updated = {item["key"]: item for item in actual[0]["rows"]}
            assert actual[1] == dict(ok=True, rows=[actual[5]["rows"][255], updated["r5"]])
            expected = deepcopy(actual[5])
            expected["rows"][5]["key"] = expected["rows"][5]["data"]["id"] = "new"
            assert actual[2] == expected
    assert snapshot.read_bytes() == original
    for fault in ("duplicate", "field_order", "fingerprint"):
        saved = json.loads(original)
        last = saved["expected"][-1]
        if fault == "duplicate":
            last["key"] = last["fields"][1]["value"] = "r1"
        elif fault == "field_order":
            last["fields"].reverse()
        else:
            last["fields"][0]["fingerprint"]["tag"] = "b" * 129
        snapshot.write_text(json.dumps(saved), encoding="utf-8")
        assert not call("batch", "extract", "--baseline", snapshot, data=frame(subset), code=2).stdout


with TemporaryDirectory() as tmp:
    compare_keys(Path(tmp))
    compare(Path(tmp), "aria", aria()[0])
    compare(Path(tmp), "table", table()[0])
    source = ROOT / "examples/memory"
    snapshots = []
    for name in ("first", "second"):
        path = Path(tmp) / f"{name}.json"
        call("record", source / f"{name}.html", "--schema", source / f"{name}.json", "--output", path, code=0)
        snapshots.append(path)
    approved = Path(tmp) / "approved.json"
    call("learn", *snapshots, "--approve", "--output", approved, code=0)
    original = approved.read_bytes()
    pages = [source / f"{name}.html" for name in ("changed", "first", "second", "changed")]
    for options in ([], ["--recover-at", "88"]):
        args = ["--memory", approved, *options]
        wire = b"".join(frame(page.read_text(encoding="utf-8")) for page in pages)
        expected = []
        for path in pages:
            single = call("extract", path, *args)
            expected.append(dict(ok=single.returncode == 0, rows=compact(json.loads(single.stdout))))
        batch = call("batch", "extract", *args, data=wire + frame("") + wire, code=1)
        assert [json.loads(line) for line in batch.stdout.splitlines()] == (
            expected + [dict(ok=False, error="no_rows")] + expected)
    assert approved.read_bytes() == original
    for args in (["--memory", snapshots[0]], ["--memory", approved, "--recover-at", "74"],
                 ["--baseline", snapshots[1], "--memory", approved]):
        assert not call("batch", "extract", *args, data=frame(""), code=2).stdout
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
print("Batch extraction matched single-page exports, checked sparse and reordered keys, and isolated invalid frames")
