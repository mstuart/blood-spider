#!/usr/bin/env python3
"""Build the example and this checkout as two members of a temporary workspace."""

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def main(url):
    example = Path(__file__).resolve().parent
    root = example.parents[1]
    with tempfile.TemporaryDirectory() as folder:
        workspace = Path(folder)
        shutil.copytree(root / "src", workspace / "src")
        shutil.copyfile(root / "package.lock", workspace / "package.lock")
        # Blood requires the toolchain pin at workspace scope.
        manifest = (root / "package.blood").read_text()
        (workspace / "package.blood").write_text(
            "".join(line for line in manifest.splitlines(True) if not line.strip().startswith("toolchain:"))
        )
        (workspace / "workspace.blood").write_text(
            'Workspace { members: [".", "examples/hooks"], toolchain: "0.0.27" }\n'
        )
        app = workspace / "examples/hooks"
        shutil.copytree(example / "src", app / "src")
        shutil.copyfile(example / "package.blood", app / "package.blood")
        binary = workspace / ("headings.exe" if sys.platform == "win32" else "headings")
        subprocess.run(["blood", "build", "headings.main", "--dev", "--offline", "--frozen", "-o", binary],
                       cwd=workspace, check=True, stdout=sys.stderr)
        return subprocess.run([binary, url]).returncode


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python3 examples/hooks/run.py URL")
    sys.exit(main(sys.argv[1]))
