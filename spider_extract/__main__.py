"""Run each parser in a short-lived, memory-limited interpreter."""

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path


def options():
    parser = argparse.ArgumentParser(
        prog="python3 -m spider_extract", description="Extract data from saved files on Linux."
    )
    commands = parser.add_subparsers(required=True, dest="command")
    for name, help_text in [
        ("read", "Read text and metadata from HTML, PDF, DOCX, XLSX or PPTX"),
        ("query", "Select HTML or XML nodes or evaluate a scalar expression"),
        ("article", "Select a region of multilingual prose from HTML"),
        ("structured", "Read HTML discovery and JSON-LD, JSON, JSONL or CSV"),
        ("suggest", "Infer and verify a native Spider schema from HTML"),
    ]:
        command = commands.add_parser(name, help=help_text)
        command.add_argument("file", help="local regular file")
        if name == "read":
            command.allow_abbrev = False
            command.add_argument(
                "--speaker-notes", action="store_true", help="include private PPTX speaker notes"
            )
            command.add_argument(
                "--ocr", action="store_true", help="try local English OCR on PDF pages without text"
            )
        if name == "query":
            group = command.add_mutually_exclusive_group(required=True)
            group.add_argument("--xpath", help="XPath 1.0 expression")
            group.add_argument("--css", help="CSS selector")
            command.add_argument("--attr", help="attribute to return for CSS matches")
            command.add_argument("--xml", action="store_true", help="parse strict XML")
        if name in ("structured", "suggest"):
            command.add_argument(
                "--spider",
                default=str(Path(__file__).resolve().parents[1] / "spider"),
                help="trusted native executable for saved HTML",
            )
    args = parser.parse_args()
    if getattr(args, "attr", None) is not None and args.css is None:
        parser.error("--attr needs --css")
    return vars(args)


def main():
    args = options()
    if sys.platform != "linux" or sys.version_info < (3, 11):
        print("spider_extract requires Linux and Python 3.11+", file=sys.stderr)
        return 2
    program = "import sys; sys.path.insert(0, sys.argv[1]); from spider_extract.worker import main; main()"
    try:
        # The supervisor owns temporary files even if a parser exceeds a limit.
        with tempfile.TemporaryDirectory() as work:
            result = subprocess.run(
                [sys.executable, "-I", "-B", "-c", program, str(Path(__file__).resolve().parents[1])],
                check=False,
                input=json.dumps(dict(args, work=work)).encode(),
                capture_output=True,
                timeout=15,
            )
        if result.returncode in (0, 1) and result.stdout:
            sys.stdout.buffer.write(result.stdout)
            return result.returncode
        if result.returncode == 2 and result.stderr:
            sys.stderr.buffer.write(result.stderr)
        else:
            print("spider_extract: parser stopped or exceeded resources", file=sys.stderr)
    except (OSError, subprocess.TimeoutExpired):
        print("spider_extract: I/O error or timeout", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
