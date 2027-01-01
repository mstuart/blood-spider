"""Replay the release reader on 1,333 pinned pages. Review changes with --candidate."""

import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from articles import run as articles
from quality import run as paired
from readability import run as fresh
from reader_snapshots import CURRENT, SNAPSHOTS, snapshot


def replay(binary, work, name, pages, reference):
    from trafilatura.utils import normalize_unicode, remove_control_characters

    outputs, rows, statuses, changes = [], [], [], []
    failures = {}
    path = work / "page.html"
    for index, (key, body, label) in enumerate(pages):
        path.write_bytes(body)
        text, status = articles.extract(binary, path)
        if name == "snippets":
            canonical = normalize_unicode(remove_control_characters(text))
            row = list(paired.snippets.count(label, canonical))
        elif name == "articles":
            canonical = text
            row = list(articles.compare(articles.TOKEN.findall(label.get("articleBody") or ""),
                                        articles.TOKEN.findall(text)))
        else:
            canonical = text
            row = list(fresh.compare(fresh.reference_tokens(label), fresh.TOKEN.findall(text)))
        if status == "ok" and not canonical.strip():
            status = "empty"
        if status != "ok":
            failures[key] = status
        outputs.append(text)
        statuses.append(status)
        rows.append(row)
        page_sha = paired.digest(text.encode())
        if row != reference["rows"][index] or (
                "digests" in reference and page_sha != reference["digests"][index]):
            changes.append(dict(index=index, before=reference["rows"][index], after=row,
                                output_sha256=page_sha))
    previous_failures = reference["failures"]
    if any(previous_failures.get(key) != status for key, status in failures.items()):
        raise ValueError(f"{name}: new or changed reader failure. Review every status.")
    resolved = {key: status for key, status in previous_failures.items() if key not in failures}
    if name == "readability":
        scores = fresh.scores(dict(rows=rows, failures=failures))
        previous = reference["scores"]
    else:
        scores = paired.summary(name, rows, statuses)
        previous = reference["scores"]["all"]
    if scores["f1"] < previous["f1"] - 1e-12:
        raise ValueError(f"{name}: reader F1 regressed")
    return dict(pages=len(outputs), output_sha256=articles.digest(outputs),
                previous_sha256=reference["output_sha256"], non_ok=len(failures),
                status_sha256=paired.fingerprint(failures), resolved=resolved, changes=changes,
                previous_f1=round(previous["f1"], 10), scores={
                    k: round(v, 10) if isinstance(v, float) else v for k, v in scores.items()})


def measure(args):
    binary = args.spider.resolve(strict=True)
    info = articles.binary_info(binary)
    report = {}
    archive = json.loads(paired.RESULTS.read_text())
    with TemporaryDirectory() as tmp:
        for name in ("articles", "snippets"):
            data, pages = paired.inputs(name, getattr(args, name))
            if paired.fingerprint(data) != paired.INPUT_PINS[name]:
                raise ValueError(f"{name} inputs changed")
            run = archive[name]["live"]["article"]
            run["failures"] = {key: status for key, status in zip(data["ids"], run["status"], strict=True)
                               if status != "ok"}
            inputs = ((key, html.encode(), label) for key, (label, html, _) in zip(data["ids"], pages, strict=True))
            report[name] = replay(binary, Path(tmp), name, inputs, run)
        ids, sources = fresh.inputs(args.readability)
        reference = json.loads(fresh.RESULTS.read_text())["readers"]["spider"]
        pages = ((page[0], raw.decode(errors="replace").encode(), label)
                 for page, (raw, label) in zip(ids, sources, strict=True))
        report["readability"] = replay(binary, Path(tmp), "readability", pages, reference)
    if info != articles.binary_info(binary):
        raise ValueError("Executable changed during replay")
    if args.candidate:
        return report
    if report != snapshot(args.snapshot):
        raise ValueError("Reader changed. Score and review a candidate before updating the reference.")
    return {"executable": info, **report}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ["spider", "articles", "snippets", "readability"]:
        parser.add_argument("--" + flag, type=Path, required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--snapshot", choices=SNAPSHOTS, default=CURRENT,
                      help="reviewed reference to check (default: %(default)s)")
    mode.add_argument("--candidate", action="store_true", help="Print a proposed scorecard for manual review")
    print(json.dumps(measure(parser.parse_args()), indent=2))
