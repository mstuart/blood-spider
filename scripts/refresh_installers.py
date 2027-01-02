"""Check or refresh all CLI installers from the same published release."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import tarfile
import zipfile

from formula import formula
from package import VERSION
from scoop_manifest import manifest

ROOT = Path(__file__).resolve().parents[1]
TARGETS = ("linux-x86_64", "linux-arm64", "macos-arm64", "windows-x86_64")


def installers(directory):
    # Check every archive before writing anything. A rebuild of the same tag
    # can have different bytes from the archives that users actually download.
    sums = (directory / "SHA256SUMS.txt").read_text().splitlines()
    pins = {"version": VERSION}
    for target in TARGETS:
        windows = target.startswith("windows")
        suffix = ".zip" if windows else ".tar.gz"
        name = f"blood-spider-{VERSION}-{target}{suffix}"
        digest = hashlib.sha256((directory / name).read_bytes()).hexdigest()
        if sums.count(f"{digest}  {name}") != 1:
            raise ValueError(f"Missing or incorrect release checksum for {name}")
        if not windows:
            pins[target.replace("-", "_")] = digest

    shell = ROOT / "install.sh"
    script = shell.read_text()
    for key, value in pins.items():
        script, count = re.subn(rf"^{key}=.*$", f"{key}={value}", script, flags=re.MULTILINE)
        if count != 1:
            raise ValueError(f"Expected one {key} assignment in install.sh")

    return {
        ROOT / "Formula/blood-spider.rb": formula(directory) + "\n",
        ROOT / "bucket/blood-spider.json": json.dumps(manifest(directory), indent=4) + "\n",
        shell: script,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="the four native archives and SHA256SUMS.txt")
    parser.add_argument("--write", action="store_true", help="update the checkout instead of checking it")
    args = parser.parse_args()
    try:
        outputs = installers(args.directory)
    except (OSError, ValueError, KeyError, tarfile.TarError, zipfile.BadZipFile) as error:
        parser.error(str(error))
    changed = [path for path, text in outputs.items() if not path.exists() or path.read_text() != text]
    if changed and not args.write:
        parser.error("Stale installers: " + ", ".join(str(path.relative_to(ROOT)) for path in changed))
    for path in changed:
        path.write_text(outputs[path], encoding="utf-8", newline="\n")
    print(f"Homebrew, Scoop and install.sh match Spider {VERSION}")
