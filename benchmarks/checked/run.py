"""Compare local single-page and batch extraction with a fixture-specific lxml reader."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
import platform
import re
from statistics import median
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
_original_path = sys.path.copy()
sys.path.insert(0, str(HERE.parent))
from associations.run import check, digest, fixture_digest, score, unique
from associations.fixtures import COLUMNS, ROUTES, SCHEMAS, aria, fixtures, keyed, table
sys.path[:] = _original_path

ARCHIVE = HERE / "results.json"
MODES = {
    "schema": ("--schema", "schema.json"),
    "strict": ("--baseline", "baseline.json"),
    "recover": ("--baseline", "baseline.json", "--recover-at", "75"),
}
METHODS = [f"{reader}.{mode}" for reader in ("page", "batch") for mode in MODES] + ["lxml"]
PAGES = {kind: [(name, html, expected) for family, name, (html, expected) in fixtures() if family == kind]
         for kind in SCHEMAS}


def order(round_id):
    return METHODS[round_id:] + METHODS[:round_id]


def command(binary, path, *args, data=b""):
    proc = subprocess.run([binary, *args], cwd=path, input=data, capture_output=True, timeout=15)
    check(proc.returncode in (0, 1), f"{args} failed. {proc.stderr.decode(errors='replace')[:200]}")
    return proc


def prepare(binary, root):
    for kind, source in (("table", table()), ("aria", aria())):
        path = root / kind
        path.mkdir()
        (path / "schema.json").write_text(json.dumps(SCHEMAS[kind]), encoding="utf-8")
        for name, html, _ in PAGES[kind]:
            (path / (name + ".html")).write_text(html, encoding="utf-8")
        check((path / "stable.html").read_text(encoding="utf-8") == source[0], "wrong baseline input")
        proc = command(binary, path, "record", "stable.html", "--schema", "schema.json",
                       "--output", "baseline.json")
        check(proc.returncode == 0, f"failed to record {kind}")


def spider_pass(binary, root, method):
    reader, mode = method.split(".")
    outputs = []
    for kind, pages in PAGES.items():
        path = root / kind
        if reader == "batch":
            stream = "".join(json.dumps(html) + "\n" for _, html, _ in pages).encode()
            proc = command(binary, path, "batch", "extract", *MODES[mode], data=stream)
            check(proc.stdout.endswith(b"\n"), f"{method} incomplete frame")
            replies = [json.loads(line, object_pairs_hook=unique) for line in proc.stdout.splitlines()]
            check(len(replies) == len(pages), f"{method} lost or added pages")
            check(proc.returncode == int(any(not page["ok"] for page in replies)), f"{method} exit code")
            outputs.extend(replies)
        else:
            for name, _, _ in pages:
                proc = command(binary, path, "extract", name + ".html", *MODES[mode])
                rows = json.loads(proc.stdout, object_pairs_hook=unique)
                outputs.append({"ok": proc.returncode == 0, "rows": rows})
    return outputs


def normalize(method, outputs):
    # Order by fixture route, independent of document order. Preserve every status
    # so a batch cannot quietly turn a recovered field into an ordinary success.
    prices, statuses = [], []
    pages = iter(outputs)
    for kind, cases in PAGES.items():
        fields = [field["name"] for field in SCHEMAS[kind]["fields"]]
        for name, _, _ in cases:
            label = f"{method} {kind}/{name}"
            page = next(pages)
            check(set(page) == {"ok", "rows"}, f"{label} invalid envelope")
            rows = page["rows"]
            by_route = {row["key"]: row for row in rows}
            check(len(rows) == len(ROUTES) and set(by_route) == set(ROUTES), f"{label} invalid keys")
            check(page["ok"] is all(row["ok"] for row in rows), f"{label} page status")
            for route in ROUTES:
                row = by_route[route]
                data = row["data"]
                if method.startswith("batch."):
                    check(set(row) == {"key", "ok", "data", "status"}, f"{label} invalid compact row")
                    status = row["status"]
                else:
                    status = unique([(item["name"], item["status"]) for item in row["checks"]])
                check(set(data) == set(fields) == set(status), f"{label} invalid fields")
                check(data["route"] == route and status["route"] == "ok", f"{label} changed route")
                check(row["ok"] is all(v is not None for v in data.values()), f"{label} row status")
                prices.extend(data[k] for k in fields[1:])
                statuses.extend(status[k] for k in fields[1:])
    return {"prices": prices, "statuses": statuses}


def lxml_reader():
    from lxml import etree, html

    # Compile once for a Python process that already knows this markup.
    id_nodes = etree.XPath(".//*[@id]")
    rows = {"table": etree.XPath("./tbody/tr"), "aria": etree.XPath("./section")}
    cells = {"table": etree.XPath("./td"), "aria": etree.XPath("./b[@class='amount']")}

    def read():
        prices = []
        for kind, cases in PAGES.items():
            names = COLUMNS if kind == "table" else COLUMNS[:1]
            attr = "headers" if kind == "table" else "aria-labelledby"
            for _, text, _ in cases:
                root = html.fragment_fromstring(text)
                sources = defaultdict(list)
                for node in id_nodes(root):
                    sources[node.get("id")].append(node)
                indexed = {}
                for row in rows[kind](root):
                    matches = defaultdict(list)
                    for cell in cells[kind](row):
                        ids = cell.get(attr, "").split()
                        if any(len(sources[key]) != 1 for key in ids):
                            continue
                        refs = [sources[key][0] for key in ids]
                        if kind == "table":
                            if [ref.get("scope") for ref in refs] != ["row", "colgroup", "col"]:
                                continue
                            if refs[0].getparent() is not row:
                                continue
                            refs = refs[1:]
                        matches[tuple(ref.text for ref in refs)].append(int(cell.text))
                    indexed[row.get("data-key")] = matches
                for route in ROUTES:
                    for name in names:
                        values = indexed[route][name]
                        prices.append(values[0] if len(values) == 1 else None)
        return {"prices": prices}

    return read, ".".join(map(str, etree.LXML_VERSION[:3])), ".".join(map(str, etree.LIBXML_VERSION))


def answers():
    # The semantic oracle is generated from source records before rendering.
    # A separate positional key checks what the schema alone actually requests.
    semantic, positions = [], []
    for kind, cases in PAGES.items():
        row_path, cell_path = ("./tbody/tr", "./td") if kind == "table" else ("./section", "./b")
        for name, html, expected in cases:
            check(expected == keyed(kind, html), f"bad answer key for {kind}/{name}")
            semantic.extend(expected)
            rows = {row.get("data-key"): row for row in ET.fromstring(html).findall(row_path)}
            positions.extend(int(cell.text) for route in ROUTES for cell in rows[route].findall(cell_path))
    return semantic, positions


def score_outputs(outputs):
    semantic, positions = answers()
    check(set(outputs) == {*MODES, "lxml"}, "missing or unknown modes")
    counts = {}
    for mode, result in outputs.items():
        fields = {"prices"} if mode == "lxml" else {"prices", "statuses"}
        check(set(result) == fields and all(type(v) is list for v in result.values()), "invalid arrays")
        prices = result["prices"]
        counts[mode] = score(prices, semantic)
        if mode in ("lxml", "recover"):
            check(prices == semantic, f"{mode} disagrees with source records")
        if mode == "schema":
            check(prices == positions, "schema disagrees with selectors")
        if mode == "strict":
            check(counts[mode]["wrong"] == 0, "strict published a wrong value")
            offset = 0
            for cases in PAGES.values():
                for name, _, expected in cases:
                    if name in ("stable", "same-ids-0", "new-value"):
                        check(prices[offset:offset + len(expected)] == expected, "strict lost a control")
                    offset += len(expected)
        if mode != "lxml":
            for price, status in zip(prices, result["statuses"], strict=True):
                check(isinstance(status, str) and status, "empty status")
                check((price is not None) == (status in ("ok", "recovered")), "status/value mismatch")
                check(mode == "recover" or status != "recovered", "unexpected recovery")
    return counts


def output_hash(output):
    return digest(json.dumps(output, sort_keys=True).encode())


def summary(outputs, rounds):
    counts = score_outputs(outputs)
    samples = {method: [] for method in METHODS}
    check(len(rounds) == len(METHODS), "unexpected round count")
    for i, entries in enumerate(rounds):
        for method, entry in zip(order(i), entries, strict=True):
            name, ns, checksum = entry
            check(name == method, "changed method order")
            check(type(ns) is int and ns > 0, "invalid duration")
            check(checksum == output_hash(outputs[method.split(".")[-1]]), f"{name} changed output")
            samples[name].append(ns)
    wins = {mode: sum(a < b for a, b in zip(samples["batch." + mode], samples["page." + mode], strict=True))
            for mode in MODES}
    return dict(counts=counts, median_ns={name: median(times) for name, times in samples.items()},
                faster_batch_rounds=wins)


def verify(report):
    check(report["fixtures_sha256"] == fixture_digest(), "changed fixtures or answer key")
    check(re.fullmatch(r"spider \d+\.\d+\.\d+", report["spider"]), "invalid version")
    check(re.fullmatch("[0-9a-f]{64}", report["spider_sha256"]), "invalid binary digest")
    check(report["lxml"] == "6.1.1", "expected lxml 6.1.1")
    for package in ("python", "libxml2"):
        check(re.fullmatch(r"\d+\.\d+\.\d+", report[package]), f"invalid {package} version")
    check(isinstance(report["host"], str) and report["host"], "missing host")
    computed = summary(report["outputs"], report["rounds"])
    check(output_hash(computed) == output_hash(report["summary"]), "incorrect summary")
    return computed


def check_batch(binary, report):
    verify(report)
    binary = binary.resolve(strict=True)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        prepare(binary, root)
        for mode in MODES:
            method = "batch." + mode
            output = normalize(method, spider_pass(binary, root, method))
            check(output_hash(output) == output_hash(report["outputs"][mode]),
                  f"{method} values or statuses changed")
    return {name: report["summary"]["counts"][name] for name in MODES}


def run(binary, timed):
    binary = binary.resolve(strict=True)
    binary_hash = digest(binary.read_bytes())
    read_lxml, version, libxml2 = lxml_reader()
    check(version == "6.1.1", "install lxml==6.1.1 to repeat this comparison")
    outputs, rounds = {}, []
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        prepare(binary, root)
        for i in range(-1, len(METHODS) if timed else 0):
            entries = []
            for method in order(max(i, 0)):
                start = time.perf_counter_ns() if i >= 0 else 0
                raw = read_lxml() if method == "lxml" else spider_pass(binary, root, method)
                elapsed = time.perf_counter_ns() - start if i >= 0 else 0
                output = raw if method == "lxml" else normalize(method, raw)
                del raw
                mode = method.split(".")[-1]
                checksum = output_hash(output)
                check(checksum == output_hash(outputs.setdefault(mode, output)), f"{method} output changed")
                entries.append([method, elapsed, checksum])
            if i >= 0:
                rounds.append(entries)
            else:
                counts = score_outputs(outputs)
        if not timed:
            return counts
    check(digest(binary.read_bytes()) == binary_hash, "Spider binary changed during measurement")
    report = dict(spider=subprocess.check_output([binary, "--version"], timeout=15, text=True).strip(),
                  spider_sha256=binary_hash, lxml=version, libxml2=libxml2, python=platform.python_version(),
                  host=f"{platform.system()} {platform.machine()}", fixtures_sha256=fixture_digest(),
                  outputs=outputs, rounds=rounds, summary=summary(outputs, rounds))
    verify(report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--spider", type=Path, help="measure the CLI and lxml, writing JSON to stdout")
    action.add_argument("--smoke", type=Path, help="run each reader once without timing")
    action.add_argument("--check", type=Path, help="compare a local Spider build with the archive")
    action.add_argument("--verify", type=Path, nargs="?", const=ARCHIVE, help="check the archive offline")
    args = parser.parse_args()
    try:
        if args.verify or args.check:
            report = json.loads((args.verify or ARCHIVE).read_text(encoding="utf-8"), object_pairs_hook=unique)
            result = check_batch(args.check, report) if args.check else verify(report)
        else:
            result = run(args.spider or args.smoke, bool(args.spider))
        print(json.dumps(result, indent=2))
    except (ImportError, KeyError, OSError, TypeError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f"Checked extraction benchmark failed. {error}\n")


if __name__ == "__main__":
    main()
