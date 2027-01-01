"""Build and smoke-test a native Spider package on its target host."""
import hashlib
import io
import json
import os
from pathlib import Path
import posixpath
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import zipfile

VERSION = "0.70.0"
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


def check_price(exe):
    args = [exe, "extract", "examples/changed.html"]
    direct = subprocess.check_output([*args, "--css", ".price", "--values"], timeout=30)
    if json.loads(direct) != ["49.00"]:
        raise ValueError("Expected the selector to match the crossed-out price")
    result = subprocess.run([*args, "--baseline", "examples/regression.json"],
                            capture_output=True, timeout=30)
    if result.returncode != 1:
        raise ValueError(f"Expected a price conflict, got exit {result.returncode}: {result.stderr!r}")
    row, = json.loads(result.stdout)
    price, = [check for check in row["checks"] if check["name"] == "price"]
    if (row["ok"] is not False or row["data"]["price"] is not None or price["status"] != "conflict"
            or price["value"] != "49.00" or price["witness_value"] != "29.00"):
        raise ValueError("Expected a withheld price and both conflicting observations")


def check_package(binary, windows):
    folder = Path.cwd()
    exe = folder / binary
    for asset in ("examples/README.md", "examples/read-mixed.sh", "examples/focus_batch.py", "examples/verify_story.py", "docs/public/cover.svg"):
        if not Path(asset).is_file():
            raise ValueError(f"Missing packaged documentation: {asset}")
    if subprocess.check_output([exe, "--version"], text=True).strip() != f"spider {VERSION}":
        raise ValueError("Version mismatch")
    run(exe, "test", "examples/regression.json")
    check_price(exe)
    focus = subprocess.check_output([exe, "markdown", "examples/harbor-guide.html", "--focus"],
                                    timeout=30).decode()
    if ("| Fish market | West Pier |" not in focus or "| Botanical garden | North Pier |" not in focus
            or "More trips" in focus):
        raise ValueError("The harbor guide lost a boarding point or kept the trip links")
    table = subprocess.check_output([exe, "prose", "examples/connection-table.html", "--markdown"],
                                    timeout=30).decode()
    if "| [West Pier](/west) | Red line | Weekdays until noon | North entrance |" not in table or "South entrance" in table:
        raise ValueError("Check the corrected boarding point in the packaged timetable")
    check_batch(exe, folder)
    run(exe, "discover", "examples/discover.html")
    run(exe, "extract", "examples/original.html", "--schema", "examples/product.json")
    run(exe, "article", "examples/article.html", "--text")
    for sample, expected in (("pier-walk", b"West Pier 18 minutes along the river"),
                             ("harbor-notice", b"07:15")):
        body = subprocess.check_output([exe, "article", f"examples/{sample}.html", "--text"], timeout=30)
        if expected not in body:
            raise ValueError(f"Missing article text in {sample}")
    run(exe, "jsonld", "examples/jsonld.html", "--type", "Offer")
    queue = folder / "work"
    subprocess.run([exe, "frontier", "enqueue", queue],
                   input=b"https://example.invalid/\nhttps://example.invalid/#top\n",
                   check=True, timeout=30)
    snapshot = subprocess.check_output([exe, "frontier", "status", queue], timeout=30)
    if b'"pending":1,' not in snapshot:
        raise ValueError("packaged frontier did not collapse duplicate seeds")
    report = folder / "inspection.html"
    run(exe, "inspect", "examples/original.html", "--schema", "examples/product.json", "--output", report)
    if "Field Notes" not in report.read_text(encoding="utf-8"):
        raise RuntimeError("packaged inspector did not include the fixture")
    if not windows:
        # Run in the unpacked directory so a missing example cannot pass via the checkout.
        for name, fragments, warning in (
            ("prose.html", (b"**east pier**", b"[timetable](/timetable)"), False),
            ("discover-table.html", (b"# Books at the fair", b"| WB-02 |", b"| SV-04 |"), True),
        ):
            mixed = subprocess.run(["sh", "examples/read-mixed.sh", f"examples/{name}"],
                                   env={**os.environ, "SPIDER_BIN": str(exe)},
                                   check=True, capture_output=True, timeout=10)
            if any(mixed.stdout.count(part) != 1 for part in fragments) or bool(mixed.stderr) != warning:
                raise ValueError(f"Unexpected packaged reader output for {name}")
        probe = subprocess.run([folder / "spider-pool"], check=True, timeout=5,
                               input=b"BSP1 1 1000 524288\nhttp://example.invalid/\n",
                               capture_output=True)
        if probe.stdout != struct.pack("<7I", 4, 0, 0, 0, 0, 0, 0) or probe.stderr:
            raise ValueError("HTTPS worker failed its offline protocol check")


def packaged_readme(name, files):
    """Keep bundled links local and point source-only files at the release tag."""
    base = f"https://github.com/mstuart/blood-spider/blob/v{VERSION}/"

    def resolve(match):
        path = match.group("path")
        if not path:  # Inline code.
            return match[0]
        target = posixpath.normpath(posixpath.join(posixpath.dirname(name), path))
        if target in files or any(entry.startswith(target + "/") for entry in files):
            return path
        return base + target

    # Match only relative file paths in inline links, leaving fragments and
    # query strings in place. Read bytes to preserve the checkout's line endings.
    link = re.compile(r"`[^`]*`|(?<=\]\()(?P<path>[\w.-][\w./-]*)(?=[?#)])")
    lines = Path(name).read_bytes().decode("utf-8").splitlines(keepends=True)
    fence = None
    for index, line in enumerate(lines):
        if fence:
            if line.strip() == fence:
                fence = None
        elif opening := re.match(r"^ {0,3}(`{3,}|~{3,})", line):
            fence = opening[1]
        elif not line.startswith(("    ", "\t")):
            lines[index] = link.sub(resolve, line)
    return "".join(lines).encode("utf-8")


def package(target, binary, suffix):
    windows = target == "windows-x86_64"
    files = [binary, "LICENSE", "THIRD-PARTY-NOTICES.md", "README.md", "docs/public/cover.svg"]
    if not windows:
        files.extend(["spider-pool", "pool/README.md"])
    files.extend(file.as_posix() for file in Path("notices").rglob("*") if file.is_file())
    # Match the documentation site's examples ZIP without shipping local captures.
    tracked = subprocess.check_output(["git", "ls-files", "-z", "--", "examples/"])
    files.extend(name.decode("utf-8") for name in tracked.split(b"\0") if name)
    readmes = {name: packaged_readme(name, files) for name in ("README.md", "pool/README.md") if name in files}
    Path("dist").mkdir(exist_ok=True)
    out = Path("dist") / f"blood-spider-{VERSION}-{target}{suffix}"
    if windows:
        with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for file in files:
                if file in readmes:
                    archive.writestr(file, readmes[file])
                else:
                    archive.write(file)
    else:
        with tarfile.open(out, "w:gz") as archive:
            for file in files:
                if file in readmes:
                    info = archive.gettarinfo(file)
                    info.size = len(readmes[file])
                    archive.addfile(info, io.BytesIO(readmes[file]))
                else:
                    archive.add(file, recursive=False)
    return out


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
        if not windows:
            run("cc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "pool/main.c",
                "-lcurl", "-o", "spider-pool")
        out = package(target, binary, suffix)
        # Use a clean directory so the checkout cannot hide missing fixtures.
        unpacked = Path(tmp) / "native package"
        shutil.unpack_archive(out, unpacked)
        previous = Path.cwd()
        try:
            os.chdir(unpacked)
            check_package(binary, windows)
        finally:
            os.chdir(previous)


if __name__ == "__main__":
    main(sys.argv[1])
