"""Run each reader in a fresh process. The caller supplies OS network isolation."""

import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

TIMEOUT = 10
LIMIT = 4 * 1024**2
SPIDER_ARGS = ["prose", "INPUT", "--large-file"]


def commands(spider: Path) -> dict[str, list[str]]:
    """Check versions before measurement. NODE_PATH supplies the locked JS packages."""
    binary = str(spider.resolve())
    version = subprocess.check_output([binary, "--version"], timeout=TIMEOUT)
    if version.strip() != b"spider 0.43.0":
        raise ValueError("expected Spider 0.43.0")
    node = shutil.which("node")
    if not node:
        raise ValueError("node is required for Readability")
    script = Path(__file__).resolve()
    peers = {
        "trafilatura": [sys.executable, "-B", str(script)],
        "readability": [node, str(script.with_name("readability.mjs"))],
    }
    # Both adapters check their own imports. Use the measurement environment
    # and module resolution paths so a missing package fails the entire run.
    for name, command in peers.items():
        status, _ = run(command, b"<title>Empty document</title>")
        if status not in ("ok", "empty"):
            raise ValueError(f"{name} preflight failed ({status})")
    return {"spider": [binary, *SPIDER_ARGS], **peers}


def run(command: list[str], raw: bytes) -> tuple[str, str]:
    """Return the UTF-8 text verbatim on success. Never score partial output."""
    if len(raw) > LIMIT:
        return "rejected", ""
    try:
        raw.decode("utf-8")
    except UnicodeDecodeError:
        return "rejected", ""

    spider = command[1:] == SPIDER_ARGS
    try:
        if spider:
            # --large-file requires a regular file. Keep its name independent
            # of the source path, and close it on every exit including timeout.
            with NamedTemporaryFile(suffix=".html") as page:
                page.write(raw)
                page.flush()
                args = [page.name if arg == "INPUT" else arg for arg in command]
                proc = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, timeout=TIMEOUT)
        else:
            proc = subprocess.run(command, input=raw, capture_output=True, timeout=TIMEOUT)
        if proc.returncode:
            if spider and not proc.stdout.strip():
                if proc.returncode == 1 and not proc.stderr:
                    return "empty", ""
                if proc.returncode == 2 and b"ExtractError.Limit" in proc.stderr:
                    return "rejected", ""
            return "error", ""
        text = proc.stdout.decode("utf-8")
        return ("ok", text) if text.strip() else ("empty", "")
    except subprocess.TimeoutExpired:
        return "timeout", ""
    except (OSError, UnicodeDecodeError):
        return "error", ""


if __name__ == "__main__":
    import trafilatura

    if trafilatura.__version__ != "2.4.0":
        raise SystemExit("expected Trafilatura 2.4.0")
    html = sys.stdin.buffer.read().decode("utf-8")
    text = trafilatura.extract(html, output_format="txt", include_comments=False)
    sys.stdout.buffer.write((text or "").encode("utf-8"))
