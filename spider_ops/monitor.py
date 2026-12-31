"""Aggregate queue and Linux resource measurements without reading crawl records."""

import os
import re
import stat
import subprocess
import tempfile
import time
from pathlib import Path

from pipeline.plan import decode

FIELDS = {
    "pending": "Pages awaiting completion, including leased pages",
    "leased": "Pages under a current lease",
    "succeeded": "Completed pages without errors",
    "failed": "Completed pages with errors",
    "cpu_percent": "Busy CPU percentage between samples",
    "memory_percent": "Percentage of RAM unavailable",
    "pressure_percent": "Maximum of CPU and memory percentages",
}
COUNTS = {"pending", "leased", "succeeded", "failed"}


def read_counters():
    with Path("/proc/stat").open(encoding="ascii") as stream:
        # user and nice already include guest time.
        ticks = [int(v) for v in stream.readline().split()[1:9]]
    total = sum(ticks)
    idle = ticks[3] + ticks[4]
    return total, idle


def memory():
    entries = {}
    with Path("/proc/meminfo").open(encoding="ascii") as stream:
        for line in stream:
            key, value = line.split(":", 1)
            if key in ("MemTotal", "MemAvailable"):
                entries[key] = int(value.split()[0])
    return round(100 * (1 - entries["MemAvailable"] / entries["MemTotal"]))


def cpu(previous, current):
    total = current[0] - previous[0]
    idle = current[1] - previous[1]
    if total <= 0:
        raise ValueError("CPU counter did not advance")
    return min(100, max(0, round(100 * (1 - idle / total))))


def write_pressure(path, pressure):
    """Replace only a private, user-owned pressure file in a trusted directory."""
    if path.name.startswith("frontier.db"):
        raise ValueError("reserved queue name")
    try:
        info = path.lstat()
    except FileNotFoundError:
        pass
    else:
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or info.st_nlink != 1
            or info.st_mode & 0o077
            or info.st_size > 4
            or not re.fullmatch(rb"(?:100|[0-9]{1,2})\n?", path.read_bytes())
        ):
            raise ValueError("expected a private pressure file")
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
        try:
            handle.write(str(pressure).encode())
            handle.close()
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)


def snapshot(args, previous):
    result = subprocess.run(
        [args.spider, "frontier", "status", args.directory],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=5,
        check=True,
    )
    values = decode(result.stdout)
    if (
        not isinstance(values, dict)
        or values.keys() != COUNTS
        or any(type(n) is not int or not 0 <= n < 2**53 for n in values.values())
        or values["leased"] > values["pending"]
    ):
        raise ValueError("invalid queue status")
    current = read_counters()
    busy = cpu(previous, current)
    used = memory()
    pressure = max(busy, used)
    if not 0 <= used <= 100:
        raise ValueError("invalid memory sample")
    if args.pressure:
        write_pressure(args.pressure, pressure)
    values.update(
        cpu_percent=busy, memory_percent=used, pressure_percent=pressure, timestamp=int(time.time())
    )
    return values, current


def prometheus(values):
    rows = []
    for name, help_text in FIELDS.items():
        key = "blood_spider_" + name
        rows.extend([f"# HELP {key} {help_text}", f"# TYPE {key} gauge", f"{key} {values[name]}"])
    return ("\n".join(rows) + "\n").encode()
