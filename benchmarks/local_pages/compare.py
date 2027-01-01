"""Compare two extractors on labeled HTML in a local directory."""

import argparse
from contextlib import nullcontext
import hashlib
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from score import score, summarize, validate_reference

PINS = {"trafilatura": "2.4.0", "markdown-it-py": "4.0.0", "mdurl": "0.1.2", "lxml": "6.2.1"}
FIELDS = {"id", "site", "kind", "html", "reference"}


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("repeated field in manifest")
    return result


def resolve_path(path):
    try:
        return path.resolve()
    except RuntimeError:
        # Python 3.12 raises RuntimeError for symlink loops.
        raise ValueError("could not resolve local path") from None


def snapshot(root, filename):
    if not isinstance(filename, str) or not filename or "://" in filename or "\\" in filename:
        raise ValueError("use a relative HTML path")
    name = Path(filename)
    if name.is_absolute() or ".." in name.parts or resolve_path(root / name) != root / name:
        raise ValueError("expected a file inside the manifest directory without symlinks")
    path = root / name
    if not path.is_file():
        raise ValueError("missing local HTML file")
    limit = 4 * 1024**2
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    if not raw.strip() or len(raw) > limit:
        raise ValueError("expected nonempty HTML up to 4 MiB")
    text = raw.decode("utf-8")
    if len(json.dumps(text, ensure_ascii=False).encode()) > limit:
        raise ValueError("encoded HTML exceeds 4 MiB")
    return text, hashlib.sha256(raw).hexdigest()


def pages(manifest):
    data = json.loads(manifest.read_text("utf-8"), object_pairs_hook=unique)
    if not isinstance(data, list) or not data:
        raise ValueError("expected a nonempty array of pages")
    ids, inputs = set(), set()
    for line, item in enumerate(data, 1):
        try:
            if not isinstance(item, dict) or set(item) != FIELDS:
                raise ValueError("expected id, site, kind, html and reference")
            for key in ("id", "site"):
                if not isinstance(item[key], str) or not re.fullmatch(r"[a-zA-Z0-9_.-]{1,96}", item[key]):
                    raise ValueError(f"invalid {key} label")
            if item["id"] in ids:
                raise ValueError("duplicate page id")
            validate_reference(item["reference"], item["kind"])
            reference = item["reference"].encode()
            html, digest = snapshot(manifest.parent, item["html"])
            if digest in inputs:
                raise ValueError("duplicate HTML")
            ids.add(item["id"])
            inputs.add(digest)
        except (OSError, UnicodeError):
            raise ValueError(f"entry {line}: check file access and UTF-8 encoding") from None
        except ValueError as exc:
            raise ValueError(f"entry {line}: {exc}") from exc
        row = {key: item[key] for key in ("id", "site", "kind")}
        row.update(html_sha256=digest, reference_sha256=hashlib.sha256(reference).hexdigest())
        yield row, html, item["reference"]


def binary_hash(binary):
    with binary.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def measure(manifest, binary, retry, spider, trafilatura):
    build = binary_hash(binary)
    rows = []
    for row, html, reference in pages(manifest):
        kind = row["kind"]
        for name, (text, status) in (
            ("spider", spider(binary, html, kind, retry and kind == "article")),
            ("trafilatura", trafilatura(html, kind)),
        ):
            row[name] = score(reference, text, status, kind)
        rows.append(row)
    # Later pages can start new workers, even in persistent mode.
    if binary_hash(binary) != build:
        raise ValueError("Spider executable changed during measurement")
    return dict(python=platform.python_version(), spider_sha256=build,
                resolve_streams=retry, summary=summarize(rows), rows=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, help="UTF-8 JSON array beside the saved HTML")
    parser.add_argument("--spider", type=Path, default=Path("./spider"), help="trusted local executable")
    parser.add_argument("--resolve-streams", action="store_true", help="enable saved stream recovery for articles")
    parser.add_argument("--persistent", action="store_true", help="reuse Spider workers between pages")
    args = parser.parse_args()
    try:
        binary = resolve_path(args.spider)
        if not binary.is_file() or not os.access(binary, os.X_OK):
            raise ValueError("--spider must point to an executable file")
        for name, pin in PINS.items():
            if version(name) != pin:
                raise ValueError(f"expected {name}=={pin}")
        from peers import persistent_spider, read_spider, read_trafilatura
        workers = persistent_spider(binary) if args.persistent else nullcontext(read_spider)
        with workers as spider:
            result = measure(resolve_path(args.manifest), binary, args.resolve_streams, spider, read_trafilatura)
    except ImportError:
        parser.error("install benchmarks/local_pages/requirements.txt in the active environment")
    except OSError:
        parser.error("could not read the manifest or executable")
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps({**result, "packages": PINS}, allow_nan=False, indent=2))
    failed = any(row[name]["status"] == "error" for row in result["rows"] for name in ("spider", "trafilatura"))
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
