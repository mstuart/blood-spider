"""Replay the same 0.58 memories in two or three CLIs. Only published data counts as accepted."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

LXML = "6.1.1"
LEGACY = ("0.58.0", "0.59.0")
CURRENT = LEGACY + ("0.60.0",)
ARCHIVES = {
    LEGACY: Path(__file__).with_name("results.json"),
    CURRENT: Path(__file__).with_name("results-0.60.json"),
}
# Check the recorded builds even when the executables are unavailable.
RECORDED = {
    "0.58.0": "97f0d5c223c2268a2c99ab74aaa4bb7bc9603086984cf7645ba478bf5b4067e3",
    "0.59.0": "92e49715f98c8d7a1edb1d5bd0e778f72b068b4bb50d1a727fbc5122871952e6",
    "0.60.0": "9d983ddbad77d83ea6f8a1f757a1aa4a8603874b5e30d61e57d07989a01fe742",
}


def columns(versions):
    return ["lxml"] + [f"{v}/{m}" for v in versions for m in ("default", "75")]


def page(kind, label, css, marker, value):
    attrs = f"class={css}" + (" data-field=due" if marker else "")
    if kind == "name":
        return f"<label><input {attrs} value={value}>{label}</label>"
    if kind == "legend":
        title = f"<legend>{label}</legend>" if label else ""
        return f"<fieldset>{title}<label><input {attrs} value={value}>Postal code</label></fieldset>"
    return f"{label} <b {attrs}>{value}</b>"


def cases():
    # Same value in every probe. Only the fixture's intended meaning sets the oracle.
    for kind, first, alias, wrong in [
        ("prefix", "Total", "Amount due", "Tax"),
        ("name", "Total", "Amount due", "Tax"),
        ("legend", "Shipping", "Delivery", "Billing"),
        # A rotating offer slot tracks the current price regardless of product name.
        ("offer", "Maple desk", "", ""),
    ]:
        for marker in (False, True):
            latest = "total" if marker else "price"
            path = kind + ("/marker/" if marker else "/direct/")
            saved = [("price", page(kind, first, "price", False, 29))]
            if alias:
                saved.append(("price", page(kind, alias, "price", False, 31)))
            saved.append((latest, page(kind, "", latest, marker, 30)))
            probes = {"same": first, "missing": "", "alias": alias, "wrong": wrong}
            if kind == "offer":
                probes = {"new-product": "Oak chair"}
            elif marker:
                # Neither approved selector survives. Only data-field still matches.
                probes["retired-wrong"] = wrong
            for name, label in probes.items():
                css = "new" if name == "retired-wrong" else "price"
                yield path + name, not name.endswith("wrong"), saved, page(kind, label, css, marker, 4)


def fixture_digest():
    return hashlib.sha256(json.dumps(list(cases())).encode()).hexdigest()


def invoke(binary, *args):
    p = subprocess.run([binary, *args], capture_output=True, text=True, timeout=10)
    if p.returncode and not (args[0] == "extract" and p.returncode == 1):
        raise RuntimeError((args, p.returncode, p.stderr))
    return p


def extract(binary, html, memory, flags):
    p = invoke(binary, "extract", html, "--memory", memory, *flags)
    row, = json.loads(p.stdout)
    check, = row["checks"]
    status = check["status"]
    accepted = status in ("ok", "recovered")
    if (row["ok"] != accepted or p.returncode != int(not accepted)
            or row["data"] != {"amount": 4 if accepted else None}
            or check["value"] != ("4" if accepted or status == "candidate" else "")):
        raise ValueError(row)
    return status


def check_binaries(binaries):
    versions = {len(v): v for v in ARCHIVES}.get(len(binaries))
    if not versions or any(invoke(b, "--version").stdout.strip() != "spider " + v
                           for b, v in zip(binaries, versions)):
        raise ValueError("supply 0.58.0, 0.59.0 and optionally 0.60.0 in order")
    return versions


def measure(root, binaries):
    versions = check_binaries(binaries)
    from lxml import html, __version__
    if __version__ != LXML:
        raise ValueError(f"expected lxml {LXML}, found {__version__}")
    source, schema, memory = [root / name for name in ("page.html", "schema.json", "memory.json")]
    previous = binaries[0]
    results = {}
    last = None
    for name, _, saved, probe in cases():
        if saved != last:
            snapshots = []
            for i, (css, markup) in enumerate(saved):
                field = dict(name="amount", type="number", css="." + css)
                if "<input" in markup:
                    field["attr"] = "value"
                source.write_text(markup)
                schema.write_text(json.dumps(dict(fields=[field])))
                snapshots.append(root / f"{i}.json")
                invoke(previous, "record", source, "--schema", schema, "--output", snapshots[-1])
            invoke(previous, "learn", *snapshots, "--approve", "--output", memory)
            last = saved
        source.write_text(probe)
        matches = html.document_fromstring(probe).find_class(saved[-1][0])
        if matches:
            node, = matches
            if int(node.get("value", node.text)) != 4:
                raise ValueError(probe)
        results[name] = ["ok" if matches else "missing"] + [
            extract(binary, source, memory, flags) for binary in binaries
            for flags in ([], ["--recover-at", "75"])]
    hashes = {v: hashlib.sha256(b.read_bytes()).hexdigest() for v, b in zip(versions, binaries, strict=True)}
    return dict(lxml=__version__, sha256=hashes, fixtures=fixture_digest(), columns=columns(versions),
                counts=summarize(results, versions), results=results)


def summarize(results, versions):
    size = len(columns(versions))
    truth = {name: valid for name, valid, _, _ in cases()}
    if results.keys() != truth.keys():
        raise ValueError("case coverage")
    totals = {key: [0] * size for key in ("correct", "wrong", "valid_review", "unsafe_withheld")}
    for name, row in results.items():
        if not isinstance(row, list) or len(row) != size:
            raise ValueError(name)
        for i, status in enumerate(row):
            allowed = ("ok", "missing") if i == 0 else ("ok", "candidate", "drift", "recovered")
            if status not in allowed or (i % 2 and status == "recovered"):
                raise ValueError((name, status))
            if status in ("ok", "recovered"):
                key = "correct" if truth[name] else "wrong"
            else:
                key = "valid_review" if truth[name] else "unsafe_withheld"
            totals[key][i] += 1
    return totals


def expected_row(name):
    # Fixed regression expectations, independent of the measured totals.
    direct = "/direct/" in name
    old = ["ok", "ok"] if direct else ["candidate", "recovered"]
    drift = ["drift", "drift"]
    middle = drift if name.endswith(("/wrong", "/new-product")) else old
    latest = drift if name.endswith("/retired-wrong") else middle
    return ["ok" if direct else "missing"] + old + middle + latest


def verify(report, versions=None, *, recorded=False):
    if versions is None:
        versions = next((v for v in ARCHIVES if report["columns"] == columns(v)), None)
    if versions not in ARCHIVES or report["columns"] != columns(versions):
        raise ValueError("unexpected reader versions or order")
    hashes = report["sha256"]
    if (report["fixtures"] != fixture_digest() or report["lxml"] != LXML
            or hashes.keys() != set(versions) or len(set(hashes.values())) != len(versions)
            or not all(re.fullmatch("[0-9a-f]{64}", h) for h in hashes.values())
            or report["counts"] != summarize(report["results"], versions)):
        raise ValueError("archive metadata or counts")
    for version, digest in hashes.items():
        if (recorded or digest in RECORDED.values()) and digest != RECORDED[version]:
            raise ValueError(f"incorrect build for {version}")
    for name, row in report["results"].items():
        if row != expected_row(name)[:len(report["columns"])]:
            raise ValueError(f"unexpected result for {name}: {row}")


def archive_versions(path):
    return next((v for v, p in ARCHIVES.items() if p.resolve() == path.resolve()), None)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binaries", type=Path, nargs="*", help="0.58.0, 0.59.0 and optionally 0.60.0")
    parser.add_argument("--verify", action="store_true", help="check both archives or --output offline")
    parser.add_argument("--output", type=Path, help="save a fresh run or verify one report")
    args = parser.parse_args()
    if args.verify:
        if args.binaries:
            parser.error("--verify reads saved reports only")
        for path in [args.output] if args.output else ARCHIVES.values():
            report = json.loads(path.read_text())
            stored = archive_versions(path)
            verify(report, stored, recorded=bool(stored))
            print(report["columns"], report["counts"])
    else:
        if args.output and archive_versions(args.output):
            parser.error("choose a separate output file to preserve the recorded runs")
        binaries = [path.resolve() for path in args.binaries]
        try:
            with tempfile.TemporaryDirectory() as tmp:
                report = measure(Path(tmp), binaries)
            verify(report)
        except ValueError as error:
            parser.error(str(error))
        if args.output:
            # Keep each probe on one line for review.
            rows = ",\n    ".join(f"{json.dumps(k)}: {json.dumps(v)}" for k, v in report["results"].items())
            header = json.dumps({k: v for k, v in report.items() if k != "results"})
            args.output.write_text(header[:-1] + ',\n  "results": {\n    ' + rows + '\n  }\n}\n')
        print(report["columns"], report["counts"])
