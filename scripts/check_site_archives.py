"""Check that both website downloads contain the files in the current checkout."""

import json
from pathlib import Path
import subprocess
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


def check(path, names, manifest=False):
    with ZipFile(path) as archive:
        extras = ["docs/files.json"] if manifest else []
        if archive.namelist() != [*names, *extras]:
            raise ValueError(f"{path.name} has missing, extra or out-of-order entries")
        if manifest and json.loads(archive.read(extras[0])) != names:
            raise ValueError("The source archive has a stale file list")
        for name in names:
            if archive.read(name) != (ROOT / name).read_bytes():
                raise ValueError(f"{path.name} contains a stale copy of {name}")
        print(f"Verified all {len(names)} checkout files in {path.name}")


def main():
    docs = ROOT / "docs"
    version = json.loads((docs / "package.json").read_bytes())["version"]
    raw = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT)
    files = raw.decode("utf-8").removesuffix("\0").split("\0")
    check(docs / f"dist/blood-spider-{version}.zip", files, manifest=True)
    examples = ["LICENSE", *(name for name in files if name.startswith("examples/"))]
    check(docs / f"dist/blood-spider-examples-{version}.zip", examples)


if __name__ == "__main__":
    main()
