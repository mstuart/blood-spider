"""Run the CLI shipped in the platform wheel, without a PATH lookup."""
import os
from pathlib import Path
import subprocess
import sys

EXECUTABLE = Path(__file__).resolve().parent / "native" / ("spider.exe" if os.name == "nt" else "spider")


def default_binary() -> str:
    # The standalone source client can still use Spider from the user's PATH.
    return str(EXECUTABLE) if EXECUTABLE.parent.is_dir() else "spider"


def main() -> int:
    args = [str(EXECUTABLE), *(sys.argv[1:] or ["--help"])]
    try:
        if os.name == "nt":
            return subprocess.call(args)
        os.execv(EXECUTABLE, args)
    except OSError as exc:
        print(f"blood-spider: {exc}", file=sys.stderr)
        return 1
