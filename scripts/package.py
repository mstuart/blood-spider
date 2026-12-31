"""Build and smoke-test a native Spider package on its target host."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import zipfile

VERSION = "0.27.0"
TOOLCHAIN = "0.0.27"
DIGEST = {
    "linux-x86_64": "cf8ed8424b7a6bf28425c3464ba9f4d4c005bd0a3c424a14df612ece0e28878a",
    "linux-arm64": "ad4bcbe4fe12e65ca046b0d20f3ee0da6071c7149c9a466cf1626da9133971a8",
    "macos-arm64": "cc95dee3f8a31e936fe7514a99278d6b0498cbb72079a117b37cb08515e1ce2a",
    "windows-x86_64": "38552892462cdf22eb3e1cf50a91ad9946105e298c2b87b2864ae0acc6eb0051",
}


def run(*args):
    subprocess.run(args, check=True)


def install(target, folder, suffix):
    name = f"blood-{TOOLCHAIN}-{target}{suffix}"
    archive = folder / name
    run("curl", "--fail", "--location", "--retry", "3", "--output", archive,
        f"https://github.com/anomalyco/blood/releases/download/v{TOOLCHAIN}/{name}")
    if hashlib.sha256(archive.read_bytes()).hexdigest() != DIGEST[target]:
        raise ValueError("Unexpected toolchain checksum")
    run("tar", "-xf", archive, "-C", folder)
    compiler = next(folder.rglob("blood.exe" if suffix == ".zip" else "blood"))
    os.environ["PATH"] = str(compiler.parent) + os.pathsep + os.environ["PATH"]


def check_batch(exe, folder):
    # Exercise the wire protocol and paths with spaces on every distribution target,
    # including Windows and ARM. Treat an uncertain price as a partial result.
    directory = Path("examples/collection.html").read_text(encoding="utf-8")
    wire = json.dumps(directory).encode() + b"\r\n"
    listing = json.loads(subprocess.check_output([exe, "batch", "collection"], input=wire, timeout=30))
    expected = {"text": "Ferries\n\nWest Pier 08:30\n\nNorth Pier 09:15", "blocks": 3, "region": "main"}
    if listing != {"ok": True, "collection": expected}:
        raise ValueError("Changed collection result")
    memory = folder / "approved layouts.json"
    fixtures = Path("examples/memory")
    snapshots = []
    for name in ("first", "second"):
        path = folder / f"layout {name}.json"
        run(exe, "record", fixtures / f"{name}.html", "--schema", fixtures / f"{name}.json", "--output", path)
        snapshots.append(path)
    run(exe, "learn", *snapshots, "--approve", "--output", memory)
    html = (fixtures / "changed.html").read_text(encoding="utf-8")
    frame = json.dumps(html, ensure_ascii=False).encode() + b"\r\n"
    for flags, code, price, status in (([], 1, None, "candidate"), (["--recover-at", "88"], 0, 14, "recovered")):
        proc = subprocess.run([exe, "batch", "extract", "--memory", memory, *flags], input=frame * 2,
                              capture_output=True, timeout=30)
        lines = proc.stdout.splitlines()
        if proc.returncode != code or len(lines) != 2 or lines[0] != lines[1] or not proc.stdout.endswith(b"\n"):
            raise ValueError("Invalid batch framing or exit status")
        reply = json.loads(lines[0])
        rows = {r["key"]: r for r in reply["rows"]}
        if (len(reply["rows"]) != 2 or set(rows) != {"A", "B"} or reply["ok"] is not (code == 0)
                or rows["A"]["data"]["price"] != price or rows["A"]["status"]["price"] != status
                or rows["B"]["data"]["price"] != 19 or not rows["B"]["ok"]):
            raise ValueError("Changed batch projection")


def main(target):
    windows = target == "windows-x86_64"
    suffix = ".zip" if windows else ".tar.gz"
    binary = "spider.exe" if windows else "spider"
    with tempfile.TemporaryDirectory() as tmp:
        install(target, Path(tmp), suffix)
        os.environ.update(BLOOD_TOOLCHAIN="local", BLOOD_CC="clang", BLOOD_CPU="generic")
        run("blood", "--version")
        run("blood", "pkg", "fetch")
        run("blood", "build", "--release", "--frozen", "-o", binary)
        run("git", "diff", "--exit-code", "--", "package.lock")
        exe = Path(binary).resolve()
        if subprocess.check_output([exe, "--version"], text=True).strip() != f"spider {VERSION}":
            raise ValueError("Version mismatch")
        run(exe, "test", "examples/regression.json")
        check_batch(exe, Path(tmp))
        run(exe, "discover", "examples/discover.html")
        run(exe, "extract", "examples/original.html", "--schema", "examples/product.json")
        files = [binary, "LICENSE", "THIRD-PARTY-NOTICES.md", "README.md"]
        if not windows:
            run("cc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "pool/main.c",
                "-lcurl", "-o", "spider-pool")
            files.extend(["spider-pool", "pool/README.md"])
        files.extend(str(file) for file in Path("notices").rglob("*") if file.is_file())
        Path("dist").mkdir(exist_ok=True)
        out = Path("dist") / f"blood-spider-{VERSION}-{target}{suffix}"
        if windows:
            with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                for file in files:
                    archive.write(file)
        else:
            with tarfile.open(out, "w:gz") as archive:
                for file in files:
                    archive.add(file)
        shutil.unpack_archive(out, tmp)
        run(Path(tmp) / binary, "article", "examples/article.html", "--text")
        run(Path(tmp) / binary, "jsonld", "examples/jsonld.html", "--type", "Offer")
        run(Path(tmp) / binary, "test", "examples/regression.json")
        queue = Path(tmp) / "work"
        subprocess.run([Path(tmp) / binary, "frontier", "enqueue", queue],
                       input=b"https://example.invalid/\nhttps://example.invalid/#top\n",
                       check=True, timeout=30)
        snapshot = subprocess.check_output([Path(tmp) / binary, "frontier", "status", queue], timeout=30)
        if b'"pending":1,' not in snapshot:
            raise ValueError("packaged frontier did not collapse duplicate seeds")
        report = Path(tmp) / "inspection.html"
        run(Path(tmp) / binary, "inspect", "examples/original.html", "--schema",
            "examples/product.json", "--output", report)
        if "Field Notes" not in report.read_text(encoding="utf-8"):
            raise RuntimeError("packaged inspector did not include the fixture")
        if not windows:
            probe = subprocess.run([Path(tmp) / "spider-pool"], check=True, timeout=5,
                                   input=b"BSP1 1 1000 524288\nhttp://example.invalid/\n",
                                   capture_output=True)
            if probe.stdout != struct.pack("<7I", 4, 0, 0, 0, 0, 0, 0) or probe.stderr:
                raise ValueError("HTTPS worker failed its offline protocol check")


if __name__ == "__main__":
    main(sys.argv[1])
