"""Build and check the four client archives for a native GitHub release."""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path
from zipfile import ZipFile

from package import VERSION

ROOT = Path(__file__).resolve().parents[1]
PYTHON = ROOT / "bindings/python"
NODE = ROOT / "bindings/javascript"
RUST = ROOT / "bindings/rust"
VSCODE = ROOT / "editors/vscode"
BASE = f"blood-spider-{VERSION}"


def run(*command, cwd):
    subprocess.run(command, cwd=cwd, check=True, timeout=300)


def check_files(archive, prefix, source, names):
    """Fail on a missing file, stale client or unexpected package version."""
    if archive.suffix in {".whl", ".vsix"}:
        with ZipFile(archive) as package:
            files = {name: package.read(prefix + name) for name in names}
    else:
        with tarfile.open(archive, "r:gz") as package:
            files = {name: package.extractfile(prefix + name).read() for name in names}
    for name, data in files.items():
        if data != (source / name).read_bytes():
            raise ValueError(f"{archive.name} contains an unexpected {name}")
    if "package.json" in files:
        meta = json.loads(files["package.json"])
        if (meta["name"], meta["version"]) != ("blood-spider", VERSION):
            raise ValueError(f"{archive.name} has a different package name or version")


def build(work, output):
    # Keep build and egg-info directories outside the checkout. Use a fixed
    # wheel backend, including its bundled bdist_wheel, in a fresh environment.
    run(sys.executable, "-m", "venv", "venv", cwd=work)
    python = work / "venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    run(
        python,
        "-m",
        "pip",
        "install",
        "--disable-pip-version-check",
        "--no-deps",
        "--only-binary=:all:",
        "setuptools==80.9.0",
        cwd=work,
    )
    shutil.copytree(
        PYTHON,
        work / "python",
        ignore=shutil.ignore_patterns(
            "build", "dist", "*.egg-info", "__pycache__", ".venv"
        ),
    )
    run(
        python,
        "-m",
        "pip",
        "wheel",
        "--no-index",
        "--no-deps",
        "--no-build-isolation",
        "--wheel-dir",
        work,
        "./python",
        cwd=work,
    )
    wheel = work / f"blood_spider-{VERSION}-py3-none-any.whl"
    check_files(
        wheel, "", PYTHON, ["blood_spider/__init__.py", "blood_spider/py.typed"]
    )

    run(
        "npm",
        "pack",
        "--offline",
        "--ignore-scripts",
        "--pack-destination",
        work,
        cwd=NODE,
    )
    npm = work / f"{BASE}.tgz"
    check_files(
        npm, "package/", NODE, ["package.json", "index.js", "index.d.ts", "LICENSE"]
    )

    # Cargo verifies the packaged sources by compiling the extracted crate.
    # Include only the crate's source inputs, even in a modified working tree.
    crate = work / "rust"
    crate.mkdir()
    for file in ("Cargo.toml", "Cargo.lock", "README.md", "LICENSE"):
        shutil.copyfile(RUST / file, crate / file)
    for directory in ("src", "tests"):
        shutil.copytree(RUST / directory, crate / directory)
    run("cargo", "package", "--locked", "--target-dir", work / "target", cwd=crate)
    rust = work / "target/package" / f"{BASE}.crate"
    check_files(
        rust, f"{BASE}/", RUST,
        [
            "src/lib.rs", "src/readers.rs", "src/session.rs", "src/jsonld.rs", "src/crawl.rs",
            "tests/client.rs", "tests/session.rs", "tests/jsonld.rs", "tests/crawl.rs",
            "tests/session_worker.sh", "tests/crawl_worker.sh", "README.md", "LICENSE",
        ],
    )

    vsix = work / f"{BASE}.vsix"
    run(sys.executable, VSCODE / "package.py", vsix, cwd=work)
    check_files(
        vsix,
        "extension/",
        VSCODE,
        ["package.json", "extension.js", "inspector.js", "README.md", "LICENSE"],
    )

    # Do not populate dist until all four archives have passed validation.
    output.mkdir(parents=True, exist_ok=True)
    for archive in (wheel, npm, rust, vsix):
        print(shutil.copyfile(archive, output / archive.name))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="release output directory")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        build(Path(temp).resolve(), args.directory.resolve())
