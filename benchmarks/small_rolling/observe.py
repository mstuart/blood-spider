"""Run a single client in an isolated session and timestamp complete JSONL records."""

import json
from pathlib import Path
import signal
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scheduling"))
import clock_child as timer


def capture(pipe, start):
    # Keep the raw bytes for independent validation after the timer stops.
    data = bytearray()
    stamps = []
    while block := pipe.read(65536):
        now = timer.clock() - start
        data.extend(block)
        if len(data) > timer.LIMIT:
            raise ValueError("excessive client output")
        stamps.extend([now] * block.count(b"\n"))
    if len(stamps) < 3 or not data.endswith(b"\n"):
        raise ValueError("incomplete JSONL output")
    return dict(output=data.decode("ascii"), first_ns=stamps[0], child_ns=stamps[1],
                last_ns=stamps[-1])


if __name__ == "__main__":
    signal.signal(signal.SIGALRM, timer.expired)
    with patch.object(timer, "capture", capture):
        stats = timer.measure(sys.argv[2:], sys.argv[1] == "memory", deadline=60)
    print(json.dumps(stats))
