"""Run the mixed-page example from both a checkout and a directory with spaces."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def check(binary):
    env = {**os.environ, "SPIDER_BIN": str(binary)}
    script = ROOT / "examples/read-mixed.sh"
    for fixture, options, review in (
        ("prose.html", ["prose", "--markdown"], False),
        ("discover-table.html", ["markdown", "--main"], True),
    ):
        path = ROOT / "examples" / fixture
        expected = subprocess.check_output([binary, options[0], path, options[1], "--large-file"], timeout=10)
        if review:
            assert expected.startswith(b"# Books at the fair\n"), expected
            assert expected.count(b"| WB-02 |") == expected.count(b"| SV-04 |") == 1, expected
        else:
            assert b"**east pier**" in expected and b"[timetable](/timetable)" in expected, expected
        with tempfile.TemporaryDirectory(prefix="read mixed ") as folder:
            target = Path(folder) / "-my page.html"
            target.write_bytes(path.read_bytes())
            result = subprocess.run(["sh", script, target.name], cwd=folder, env=env,
                                    capture_output=True, check=True, timeout=10)
            assert result.stdout == expected and expected, result
            assert result.stderr == (b"No prose found. Review the broader Markdown before importing it.\n"
                                     if review else b""), result

    with tempfile.TemporaryDirectory() as folder:
        page = Path(folder) / "test.html"
        page.write_text("<!doctype html><body></body>")
        for arg, code in ((page, 1), (page.with_suffix(".missing"), 2)):
            result = subprocess.run(["sh", script, arg], env=env, capture_output=True, timeout=10)
            assert result.returncode == code and not result.stdout, result
        page.write_bytes(b"x" * (4 * 1024 * 1024 + 1))
        error = subprocess.run(["sh", script, page], env=env, capture_output=True, timeout=10)
        assert error.returncode == 2 and not error.stdout and b"Review" not in error.stderr, error
    print("Mixed-page example passed on prose, a table, an empty page, a missing file and an oversized file")


if __name__ == "__main__":
    check(Path(sys.argv[1]).resolve(strict=True))
