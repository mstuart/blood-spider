"""Exercise saved-file byte boundaries without making network requests."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

binary = Path(sys.argv[1]).resolve(strict=True)
line = "Evening ferries now depart from the north pier every Friday."
tail = f"</script><main><p>{line}</p></main>".encode()
head = b"<script>"
def invoke(command, expected, *extras):
    run = subprocess.run([binary, command, fixture, *extras], capture_output=True, timeout=15)
    assert run.returncode == expected, (command, extras, run.returncode, run.stderr)
    if expected:
        assert not run.stdout, (command, extras)
    return run.stdout

with tempfile.TemporaryDirectory() as folder:
    fixture = Path(folder) / "saved.html"
    for size in (2097152, 2097153, 2400000, 4194304, 4194305):
        fixture.write_bytes(head + b"x" * (size - len(tail) - len(head)) + tail)
        for command in ("article", "collection"):
            default = invoke(command, 0 if size <= 2097152 else 2, "--text")
            extended = invoke(command, 0 if size <= 4194304 else 2, "--large-file", "--text")
            if size <= 4194304:
                assert extended == (line + "\n").encode()
                assert json.loads(invoke(command, 0, "--large-file"))["text"] == line
            if size <= 2097152:
                assert default == extended
        for flags in [[], ["--main"]]:
            body = invoke("markdown", 0 if size <= 4194304 else 2, "--large-file", *flags)
            if size <= 4194304:
                assert body == (line + "\n").encode()
        if size > 2097152:
            invoke("markdown", 2)
            invoke("extract", 2, "--css", "p")
    for bad in (b"\xff", b"<br>" * 100001, b"<div>" * 1025, b"<p>A</p>" * 20001):
        fixture.write_bytes(b"<script>" + b"x" * 2400000 + b"</script>" + bad)
        for command in ("article", "collection"):
            invoke(command, 2, "--large-file")
print("Saved reader file checks passed")
