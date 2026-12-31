"""Internal CLI worker. Always set limits before loading parsing backends."""

import json
import logging
import os
import resource
import stat
import sys
from pathlib import Path


def limit(kind, maximum):
    soft, hard = resource.getrlimit(kind)
    cap = maximum if soft == resource.RLIM_INFINITY else min(maximum, soft)
    resource.setrlimit(kind, (cap, hard))


def run(args):
    from . import office, structured, web
    from .common import MIB, parse, require

    path = Path(args["file"])
    kind = path.suffix.lower().lstrip(".")
    mode = args["command"]
    notes = args.get("speaker_notes", False)
    require(not notes or (mode == "read" and kind == "pptx"), "--speaker-notes requires a PPTX file")
    ocr = args.get("ocr", False)
    require(not ocr or (mode == "read" and kind == "pdf"), "--ocr requires a PDF file")
    binary = mode == "read" and kind in ("pdf", "docx", "pptx", "xlsx")
    size = (16 if binary else 2) * MIB
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOCTTY)
    with os.fdopen(fd, "rb") as stream:
        require(stat.S_ISREG(os.fstat(fd).st_mode), "expected a regular file")
        data = stream.read(size + 1)
    require(0 < len(data) <= size, "empty or oversized input")
    if binary:
        return office.read(kind, data, speaker_notes=notes, ocr=ocr)
    if mode == "structured" and kind in ("json", "csv", "jsonl"):
        return structured.records(kind, data.decode("utf-8-sig"))
    if mode == "query":
        return web.query(parse(data, args["xml"]), args)
    require(kind in ("html", "htm"), "unsupported extension for this command")
    root = parse(data)
    if mode in ("article", "read"):
        return web.read(root, mode == "article")
    return structured.native(data, root, args)


def main():
    limit(resource.RLIMIT_AS, 512 * 1024**2)
    limit(resource.RLIMIT_CPU, 10)
    limit(resource.RLIMIT_CORE, 0)
    logging.disable()
    try:
        from .common import MIB, Invalid, require
    except ImportError:
        print("spider_extract: install spider_extract/requirements.txt", file=sys.stderr)
        sys.exit(2)
    try:
        result, status = run(json.load(sys.stdin.buffer))
        encoded = json.dumps(result, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
        require(len(encoded) <= 8 * MIB, "result exceeds 8 MiB")
        sys.stdout.buffer.write(encoded + b"\n")
        sys.exit(status)
    except Invalid as exc:
        message = str(exc)
    except ImportError:
        message = "install spider_extract/requirements.txt"
    except MemoryError:
        message = "memory limit exceeded"
    except Exception as exc:  # noqa: BLE001 - sanitize errors from native and third-party parsers
        # External parsers can put attacker-controlled text into their errors.
        message = f"invalid input or operational failure ({type(exc).__name__})"
    print("spider_extract:", message, file=sys.stderr)
    sys.exit(2)
