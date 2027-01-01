"""Run a single client in an isolated session and timestamp complete JSONL records."""

import json
import os
import shlex
from tempfile import TemporaryDirectory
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


def group(pid, marker, helper):
    # One CLI and one HTTPS helper. A PID becomes eligible only after exec
    # and only in the private session of this observer.
    try:
        child = int(marker.read_text())
        if child > 0 and child != pid and os.getsid(child) == os.getpid() and \
                os.path.samefile(f"/proc/{child}/exe", helper):
            return {pid, child}
    except (ValueError, FileNotFoundError, ProcessLookupError):
        pass
    return {pid}


def sampled(cmd):
    # Enumerating /proc can take longer than an entire small crawl.
    # Record the helper PID before exec. Never wrap a timed command.
    if "--https-pool" not in cmd:
        return timer.measure(cmd, True, deadline=60)
    with TemporaryDirectory() as tmp:
        marker, wrapper = Path(tmp) / "pid", Path(tmp) / "pool"
        index = cmd.index("--https-pool") + 1
        helper = cmd[index]
        wrapper.write_text("#!/bin/sh\n" + f'echo "$$" > {shlex.quote(str(marker))}\n'
                           + f'exec {shlex.quote(helper)} "$@"\n')
        wrapper.chmod(0o700)
        command = list(cmd)
        command[index] = str(wrapper)
        sample = timer.watch.sample

        def watch(pid, start, stop, samples):
            with patch.object(timer.watch, "members", lambda: group(pid, marker, helper)):
                sample(pid, start, stop, samples)

        with patch.object(timer.watch, "sample", watch):
            return timer.measure(command, True, deadline=60)


if __name__ == "__main__":
    signal.signal(signal.SIGALRM, timer.expired)
    with patch.object(timer, "capture", capture):
        stats = sampled(sys.argv[2:]) if sys.argv[1] == "memory" else timer.measure(sys.argv[2:], False, deadline=60)
    print(json.dumps(stats))
