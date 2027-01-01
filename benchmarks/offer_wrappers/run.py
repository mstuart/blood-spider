"""Compare Offer price publication across wrappers. Verify saved observations with Python alone.

Each observation is [price status, published price or null, stock]. The migration
reader reuses the previous CLI's files. Each policy sees the same 72 pages.
"""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import platform
import re
import subprocess
from tempfile import TemporaryDirectory


ARCHIVE = Path(__file__).with_name("results.json")
SCHEMA = dict(rows="article", key="slot", fields=[
    dict(name="slot", css=":scope", attr="data-slot"),
    dict(name="price", css=".price", type="number", witness="[itemprop=price]"),
    dict(name="stock", css=".stock", type="integer"),
])
LAYOUTS = ("direct", "amount", "metadata", "both")
CONTROLS = ("unchanged", "updated", "normalized")
FAILURES = ("jpy", "short", "blank", "missing", "duplicate", "hidden")
SOURCES = {"baseline": ("--baseline", "29.json"), "memory": ("--memory", "memory.json")}
MODES = {"default": (), "recover_75": ("--recover-at", "75")}
READERS = ("previous", "current", "migration")
PEERS = ("lxml.numeric", "lxml.usd")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "duplicate JSON key")
    return result


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def page(layout, selector, change, amount=29):
    cls = "price" if selector == "original" else "new"
    price = f'<b class="{cls}" itemprop="price">{amount}.00</b>'
    code = {"normalized": " usd ", "jpy": "JPY", "short": "US", "blank": ""}.get(change, "USD")
    hidden = " hidden" if change == "hidden" else ""
    meta = f'<meta{hidden} itemprop="priceCurrency" content="{code}">'
    if change == "missing":
        meta = ""
    if change == "duplicate":
        meta += '<meta itemprop="priceCurrency" content="EUR">'
    if layout in ("amount", "both"):
        price = f"<div>{price}</div>"
    if layout in ("metadata", "both"):
        meta = f"<div>{meta}</div>"
    return ('<article data-slot="1" itemscope itemtype="https://schema.org/Offer">'
            f'{price}{meta}<span class="stock">8</span></article>')


def fixtures():
    training, pages = {}, {}
    for layout in LAYOUTS:
        training[layout] = {str(n): page(layout, "original", "unchanged", n) for n in (27, 29)}
        for selector in ("original", "renamed"):
            for change in CONTROLS + FAILURES:
                amount = 31 if change == "updated" else 29
                pages[f"{layout}.{selector}.{change}"] = page(layout, selector, change, amount)
    return dict(schema=SCHEMA, training=training, pages=pages)


def peers(markup):
    from lxml import html

    row = html.fromstring(markup)
    require(row.tag == "article" and row.get("data-slot") == "1", "wrong lxml row")
    price, = row.xpath(".//*[@itemprop='price']")
    stock, = row.xpath(".//*[@class='stock']")
    amount, units = float(price.text_content()), int(stock.text_content())
    codes = row.xpath(".//meta[@itemprop='priceCurrency'][not(ancestor-or-self::*[@hidden])]")
    usd = len(codes) == 1 and codes[0].get("content", "").strip().upper() == "USD"
    return {"lxml.numeric": ["returned", amount, units],
            "lxml.usd": ["returned", amount, units] if usd else ["rejected", None, units]}


def record(binary, folder, training):
    folder.mkdir()
    (folder / "schema.json").write_text(encoded(SCHEMA))
    for name, markup in training.items():
        (folder / "page.html").write_text(markup)
        subprocess.run([binary, "record", "page.html", "--schema", "schema.json", "--output", name + ".json"],
                       cwd=folder, check=True, stdout=subprocess.DEVNULL, timeout=10)
    subprocess.run([binary, "learn", "27.json", "29.json", "--approve", "--output", "memory.json"],
                   cwd=folder, check=True, stdout=subprocess.DEVNULL, timeout=10)


def unpack(frame):
    row, = frame["rows"]
    data, status = row["data"], row["status"]
    require(row["key"] == data["slot"] == "1" and status["slot"] == "ok", "unverified slot")
    require(status["stock"] == "ok" and type(data["stock"]) is int and data["stock"] == 8, "changed stock")
    published = status["price"] in ("ok", "recovered")
    require(frame["ok"] is row["ok"] is published, "inconsistent publication status")
    require(published == (data["price"] is not None), "inconsistent publication value")
    return [status["price"], data["price"], data["stock"]]


def replay(binary, folder, pages):
    frames = "".join(json.dumps(doc) + "\n" for doc in pages.values())
    for source, options in SOURCES.items():
        saved = folder / options[1]
        before = saved.read_bytes()
        for mode, flags in MODES.items():
            proc = subprocess.run([binary, "batch", "extract", *options, *flags], cwd=folder,
                                  input=frames, text=True, capture_output=True, timeout=10)
            output = [json.loads(line, object_pairs_hook=unique) for line in proc.stdout.splitlines()]
            require(proc.returncode == int(any(not f["ok"] for f in output)), f"bad exit code {proc.stderr}")
            require(saved.read_bytes() == before, "replay modified trusted input")
            yield f"{source}.{mode}", {k: unpack(f) for k, f in zip(pages, output, strict=True)}


def observe(previous, current, inputs):
    cases = {name: peers(doc) for name, doc in inputs["pages"].items()}
    with TemporaryDirectory() as tmp:
        for layout, training in inputs["training"].items():
            pages = {k: v for k, v in inputs["pages"].items() if k.startswith(layout + ".")}
            old, new = Path(tmp) / (layout + "-old"), Path(tmp) / (layout + "-new")
            record(previous, old, training)
            record(current, new, training)
            for reader, binary, folder in (("previous", previous, old), ("current", current, new),
                                           ("migration", current, old)):
                for policy, results in replay(binary, folder, pages):
                    for key, observation in results.items():
                        cases[key][f"{reader}.{policy}"] = observation
    return cases


def expected(layout, selector, change):
    safe = change in CONTROLS
    value = 31.0 if change == "updated" else 29.0
    row = {"lxml.numeric": ["returned", value, 8],
           "lxml.usd": ["returned", value, 8] if safe else ["rejected", None, 8]}
    for reader in READERS:
        for source in SOURCES:
            for mode in MODES:
                if not safe and (reader != "previous" or layout == "direct"):
                    result = ["drift", None, 8]
                elif selector == "original":
                    result = ["ok", value, 8]
                elif mode == "default":
                    result = ["candidate", None, 8]
                else:
                    result = ["recovered", value, 8]
                row[f"{reader}.{source}.{mode}"] = result
    return row


def summarize(cases):
    totals = {}
    for name, row in cases.items():
        layout, selector, change = name.split(".")
        answers = expected(layout, selector, change)
        require(row.keys() == answers.keys(), f"{name} wrong methods")
        for method, actual in row.items():
            require(encoded(actual) == encoded(answers[method]),
                    f"{name} {method} expected {answers[method]}, got {actual}")
            status, price, stock = actual
            counts = totals.setdefault(method, Counter(valid_published=0, valid_candidate=0,
                unsafe_published=0, unsafe_candidate=0, drift=0, rejected=0, stock_ok=0))
            if status in ("drift", "rejected"):
                counts[status] += 1
            else:
                prefix = "valid" if change in CONTROLS else "unsafe"
                counts[prefix + ("_candidate" if price is None else "_published")] += 1
            counts["stock_ok"] += int(stock == 8)
    return totals


def verify(report):
    inputs = fixtures()
    require(report.keys() == {"builds", "versions", "fixtures_sha256", "cases", "summary"}, "wrong fields")
    require(report["fixtures_sha256"] == sha256(encoded(inputs).encode()).hexdigest(), "changed fixtures")
    require(report["cases"].keys() == inputs["pages"].keys(), "wrong pages")
    builds, versions = report["builds"], report["versions"]
    require(builds.keys() == {"previous", "current"}, "expected two builds")
    for info in builds.values():
        require(info.keys() == {"version", "sha256"} and re.fullmatch(r"spider \d+\.\d+\.\d+", info["version"])
                and re.fullmatch("[0-9a-f]{64}", info["sha256"]), "invalid build")
    require(builds["previous"]["sha256"] != builds["current"]["sha256"], "identical builds")
    require(versions.keys() == {"python", "lxml", "libxml2"} and
            all(re.fullmatch(r"\d+\.\d+\.\d+.*", value) for value in versions.values()), "invalid versions")
    summary = summarize(report["cases"])
    require(encoded(report["summary"]) == encoded(summary), "changed summary")
    return summary


def measure(previous, current):
    from lxml import etree, __version__ as lxml_version

    inputs = fixtures()
    builds = {}
    for label, binary in (("previous", previous), ("current", current)):
        version = subprocess.check_output([binary, "--version"], text=True, timeout=10).strip()
        builds[label] = dict(version=version, sha256=sha256(binary.read_bytes()).hexdigest())
    versions = dict(python=platform.python_version(), lxml=lxml_version,
                    libxml2=".".join(map(str, etree.LIBXML_VERSION)))
    cases = observe(previous, current, inputs)
    report = dict(builds=builds, versions=versions, fixtures_sha256=sha256(encoded(inputs).encode()).hexdigest(),
                  cases=cases, summary=summarize(cases))
    verify(report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path, nargs="?")
    parser.add_argument("current", type=Path, nargs="?")
    parser.add_argument("--verify", nargs="?", const=ARCHIVE, type=Path, metavar="REPORT")
    args = parser.parse_args()
    if args.verify and not (args.previous or args.current):
        summary = verify(json.loads(args.verify.read_bytes(), object_pairs_hook=unique))
        print(json.dumps(summary, indent=2))
    elif not args.verify and args.previous and args.current:
        print(encoded(measure(args.previous.resolve(strict=True), args.current.resolve(strict=True))))
    else:
        parser.error("provide previous and current binaries or use --verify [REPORT]")


if __name__ == "__main__":
    main()
