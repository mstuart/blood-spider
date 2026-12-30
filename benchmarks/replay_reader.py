"""Replay the three 0.6 corpora against a different executable, including published archives."""

import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from articles.run import binary_info, digest, extract
from quality import run as paired
from readability import run as fresh


def replay(binary, work, pages, reference):
    outputs = []
    failures = {}
    path = work / "page.html"
    for key, body in pages:
        path.write_bytes(body)
        text, status = extract(binary, path)
        if status != "ok":
            failures[key] = status
        elif not text.strip():
            failures[key] = "empty"
        outputs.append(text)
    if failures != reference["failures"] or digest(outputs) != reference["output_sha256"]:
        raise ValueError("Reader output or status changed. Rerun and review the scored comparison.")
    return {"pages": len(outputs), "output_sha256": digest(outputs), "non_ok": len(failures)}


def measure(args):
    binary = args.spider.resolve(strict=True)
    info = binary_info(binary)
    report = {"executable": info}
    archive = json.loads(paired.RESULTS.read_text())
    with TemporaryDirectory() as tmp:
        for name in ("articles", "snippets"):
            data, pages = paired.inputs(name, getattr(args, name))
            if paired.fingerprint(data) != paired.INPUT_PINS[name]:
                raise ValueError(f"{name} inputs changed")
            run = archive[name]["live"]["article"]
            reference = dict(output_sha256=run["output_sha256"],
                             failures={key: status for key, status in zip(data["ids"], run["status"], strict=True)
                                       if status != "ok"})
            inputs = ((key, html.encode()) for key, (_, html, _) in zip(data["ids"], pages, strict=True))
            report[name] = replay(binary, Path(tmp), inputs, reference)
        ids, sources = fresh.inputs(args.readability)
        reference = json.loads(fresh.RESULTS.read_text())["readers"]["spider"]
        pages = ((page[0], raw.decode(errors="replace").encode())
                 for page, (raw, _) in zip(ids, sources, strict=True))
        report["readability"] = replay(binary, Path(tmp), pages, reference)
    if info != binary_info(binary):
        raise ValueError("Executable changed during replay")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ["spider", "articles", "snippets", "readability"]:
        parser.add_argument("--" + flag, type=Path, required=True)
    print(json.dumps(measure(parser.parse_args()), indent=2))
