"""Time byte-heavy JSON Lines batches with a short known answer per article."""

import json
import subprocess
import sys
from hashlib import sha256
from pathlib import Path
from statistics import median
from time import perf_counter_ns

binary = Path(sys.argv[1]).resolve(strict=True)
body = "The council approved changes to the north pier last Friday after public hearings."
pages = [
    f"<html><head><title>Dock {i}</title></head><body><!--"
    + "navigation and template content " * (3400 + i)
    + f"--><article><p>{body}</p></article></body></html>"
    for i in range(48)
]
payload = "".join(json.dumps(p) + "\n" for p in pages).encode()
samples = []
for trial in range(8):
    start = perf_counter_ns()
    output = subprocess.check_output([binary, "batch", "article"], input=payload, timeout=20)
    elapsed = perf_counter_ns() - start
    rows = [json.loads(line) for line in output.splitlines()]
    if len(rows) != len(pages) or any(
        not row["ok"] or row["article"]["title"] != f"Dock {i}" or row["article"]["text"] != body
        for i, row in enumerate(rows)
    ):
        raise ValueError("batch changed")
    if trial:
        samples.append(elapsed)
print(
    json.dumps(
        {
            "pages": len(pages),
            "bytes": len(payload),
            "median_ms": median(samples) / 1e6,
            "samples_ns": samples,
            "output": sha256(output).hexdigest(),
        }
    )
)
