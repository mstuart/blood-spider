"""Bundle the same verified release executables in npm and Python distributions."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
import zipfile

from package import VERSION
from refresh_installers import ROOT, installers

# Minimums from ELF symbol versions and the Mach-O deployment target. Review
# these whenever the compiler, build runners or native dependencies change.
PLATFORMS = {
    "linux-x86_64": "manylinux_2_38_x86_64",
    "linux-arm64": "manylinux_2_38_aarch64",
    "macos-arm64": "macosx_15_0_arm64",
    "windows-x86_64": "win_amd64",
}
BASE = f"blood-spider-{VERSION}"


def stage_binary(archives, target, dest):
    """Copy only the named executable and its redistribution notices."""
    windows = target.startswith("windows")
    exe = "spider.exe" if windows else "spider"
    path = archives / (f"{BASE}-{target}" + (".zip" if windows else ".tar.gz"))
    dest.mkdir(parents=True)
    with (zipfile.ZipFile(path) if windows else tarfile.open(path, "r:gz")) as archive:
        names = archive.namelist() if windows else archive.getnames()
        notices = [name for name in names if name.startswith("notices/") and not name.endswith("/")]
        if not notices:
            raise ValueError(f"No notices in {path}")
        for name in [exe, "THIRD-PARTY-NOTICES.md", *notices]:
            if ".." in name or "\\" in name or names.count(name) != 1:
                raise ValueError(f"Invalid member {name}")
            member = dest / name
            member.parent.mkdir(exist_ok=True)
            if windows:
                data = archive.read(name)
            else:
                if not archive.getmember(name).isfile():
                    raise ValueError(f"Expected a regular file: {name}")
                data = archive.extractfile(name).read()
            member.write_bytes(data)
    (dest / exe).chmod(0o755)


def pack_npm(archives, output):
    with TemporaryDirectory() as temp:
        folder = Path(temp)
        source = ROOT / "bindings/javascript"
        for filename in ("package.json", "binary.js", "cli.js", "index.js", "index.d.ts", "README.md", "LICENSE"):
            shutil.copyfile(source / filename, folder / filename)
        (folder / "cli.js").chmod(0o755)
        for target in PLATFORMS:
            stage_binary(archives, target, folder / "native" / target)
        subprocess.run(["npm", "pack", "--offline", "--ignore-scripts", "--loglevel=error",
                        "--pack-destination", output], cwd=folder, check=True)
    result = output / f"{BASE}.tgz"
    with tarfile.open(result) as archive:
        meta = json.load(archive.extractfile("package/package.json"))
        if meta["name"] != "blood-spider" or meta["version"] != VERSION:
            raise ValueError("Wrong npm package or version")
        for target in PLATFORMS:
            file = "spider.exe" if target.startswith("windows") else "spider"
            if not archive.getmember(f"package/native/{target}/{file}").mode & 0o111:
                raise ValueError(f"Lost executable bit for {target}")
    return result


def pack_python(archives, output, target):
    with TemporaryDirectory() as temp:
        folder = Path(temp)
        source = ROOT / "bindings/python"
        for filename in ("pyproject.toml", "README.md", "LICENSE"):
            shutil.copyfile(source / filename, folder / filename)
        shutil.copyfile(ROOT / "scripts/registry_wheel.py", folder / "setup.py")
        package = folder / "blood_spider"
        package.mkdir()
        for filename in ("__init__.py", "_cli.py", "py.typed"):
            shutil.copyfile(source / "blood_spider" / filename, package / filename)
        stage_binary(archives, target, package / "native")
        # Leave the source-only SDK free of launchers that could shadow Spider.
        with (folder / "pyproject.toml").open("a") as project:
            project.write('\n[project.scripts]\nblood-spider = "blood_spider._cli:main"\nspider = "blood_spider._cli:main"\n')
        subprocess.run([sys.executable, "-c", "import setuptools.build_meta as b, sys; b.build_wheel(sys.argv[1])", output],
                       cwd=folder, env=dict(os.environ, SPIDER_WHEEL_PLATFORM=PLATFORMS[target]), check=True)
    result = output / f"blood_spider-{VERSION}-py3-none-{PLATFORMS[target]}.whl"
    with zipfile.ZipFile(result) as wheel:
        file = "spider.exe" if target.startswith("windows") else "spider"
        if not (wheel.getinfo("blood_spider/native/" + file).external_attr >> 16) & 0o111:
            raise ValueError(f"Lost executable bit for {target}")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archives", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    # Verify the archive contents and hashes against both SHA256SUMS.txt and
    # the repository's reviewed installer pins before building any packages.
    for path, content in installers(args.archives).items():
        if path.read_text() != content:
            parser.error(f"Update and review the release pins in {path.name} first")
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    pack_npm(args.archives, output)
    for target in PLATFORMS:
        print(pack_python(args.archives, output, target))
