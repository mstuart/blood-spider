"""Linux-only BSM1 and BSM2 checks. Run python3 -I -B pool/store.py ./spider-pool."""
import fcntl
import os
from pathlib import Path
import resource
import signal
import subprocess
import sys
import threading

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pool.test import FRAME, PAGE, ROBOTS, Fixture, environment, frame, request, tls_server


class ColoredSlots(Fixture):
    def respond(self, site, path):
        if not path.startswith("/slot/"):
            return super().respond(site, path)
        _, _, value, n = path.split("/")
        data = bytes([int(value)]) * int(n)
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def small_limit(binary):
    # Ensure that exceeding the limit really would kill the child.
    signal.signal(signal.SIGXFSZ, signal.SIG_DFL)
    resource.setrlimit(resource.RLIMIT_FSIZE, (1048576, 1048576))
    os.execv(binary, [binary])


def fallback(binary, site):
    expected = b"".join(FRAME.pack(0, 200, 0, 0, 0, 0, len(data)) + data
                        for data in (b"/ok", b"x" * 65536))
    for setting in (None, "", "01", "yes", " 1", "1", "02", "2 ", "20", "2"):
        env = environment(CURL_CA_BUNDLE=site.ca)
        if setting is None:
            env.pop("SPIDER_POOL_MEMFD", None)
        else:
            env["SPIDER_POOL_MEMFD"] = setting
        site.clients.clear()
        # A valid opt-in must still fall back to the pipe under a 1 MiB file limit.
        cmd = [binary]
        if setting in ("1", "2"):
            cmd = [sys.executable, "-I", "-B", __file__, "--small-limit", binary]
        wire = request([site.url + "/ok"]) + request([site.url + "/sized/65536"], jobs=1)
        denied = request([site.url + "/forbidden"], jobs=1).replace(b"BSW1 ", b"BSM1 ", 1)
        result = subprocess.run(cmd, input=wire + denied, env=env,
                                capture_output=True, timeout=5)
        assert result.returncode == 1 and result.stderr == b""
        assert result.stdout == expected
        assert [p for p, _, _ in site.clients] == ["/ok", "/sized/65536"]

    # BSM2 requires a successful offer from an earlier pipe exchange.
    env = environment(CURL_CA_BUNDLE=site.ca, SPIDER_POOL_MEMFD="2")
    denied = request([site.url + "/forbidden"] * 2, jobs=1).replace(b"BSW1 ", b"BSM2 ", 1)
    site.clients.clear()
    result = subprocess.run([binary], input=denied, env=env, capture_output=True, timeout=5)
    assert result.returncode == 1 and result.stdout == result.stderr == b"" and not site.clients

    # An inherited descriptor prevents an offer. BSI1 still works.
    cmd = [sys.executable, "-I", "-B", __file__, "--occupied", binary]
    inline = request([site.url + "/sized/65536", site.url + "/ok"], jobs=1)
    wire = request([site.url + "/ok"]) + inline.replace(b"BSW1 ", b"BSI1 ", 1)
    result = subprocess.run(cmd, input=wire + denied, env=env, capture_output=True, timeout=5)
    assert result.returncode == 1 and result.stderr == b""
    assert result.stdout == expected + FRAME.pack(0, 200, 0, 0, 0, 0, 3) + b"/ok"
    assert [p for p, _, _ in site.clients] == ["/ok", "/sized/65536", "/ok"]


def rolling(site, child, send, fd):
    # A mapped first frame must be readable before the second can finish.
    for jobs in (1, 2):
        site.release.clear()
        send(["/slot/99/65536", "/barrier"], jobs)
        assert FRAME.unpack(child.stdout.read(FRAME.size)) == (0, 200, 0, 0, 0, 0, 65536)
        assert os.pread(fd, 65536, 0) == b"c" * 65536
        site.release.set()
        assert frame(child.stdout) == (200, b"", b"", b"", b"", b"/barrier")

    # Fixed windows can use the same offer. The older rolling protocol and
    # larger windows still send every byte inline and leave the store alone.
    send(["/slot/100/65536"], version="1")
    assert FRAME.unpack(child.stdout.read(FRAME.size)) == (0, 200, 0, 0, 0, 0, 65536)
    for count in (2, 17):
        data = request([site.url + "/sized/65536"] * count, jobs=2)
        child.stdin.write(data.replace(b"BSW1 ", b"BSI1 ", 1))
        child.stdin.flush()
        for _ in range(count):
            assert frame(child.stdout)[-1] == b"x" * 65536
        assert os.pread(fd, 65536, 0) == b"d" * 65536

    # Out-of-order completions and a pending refill still preserve frame order.
    paths = ["/first", "/quick", "/second"]
    send(paths, jobs=2)
    for path in paths:
        assert frame(child.stdout) == (200, b"", b"", b"", b"", path.encode())


def check(binary, site, version):
    env = environment(CURL_CA_BUNDLE=site.ca, SPIDER_POOL_MEMFD=version)
    with subprocess.Popen([binary], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, env=env) as child:
        timer = threading.Timer(20, child.kill)
        timer.start()
        try:
            def send(paths, jobs=1, version=version):
                urls = [site.url + path for path in paths]
                child.stdin.write(request(urls, jobs=jobs).replace(b"BSW1 ", f"BSM{version} ".encode(), 1))
                child.stdin.flush()

            child.stdin.write(request([site.url + "/robots.txt"], limit=ROBOTS))
            child.stdin.flush()
            assert frame(child.stdout)[-1] == b"/robots.txt"
            path = Path(f"/proc/{child.pid}/fd/3")
            assert os.readlink(path) == f"/memfd:spider-bsm{version} (deleted)"
            with path.open("rb") as store:
                fd = store.fileno()
                assert os.fstat(fd).st_size == PAGE * 16
                assert os.fstat(fd).st_mode & 0o777 == 0o400
                # Linux F_SEAL_SEAL, F_SEAL_SHRINK, F_SEAL_GROW, F_SEAL_FUTURE_WRITE.
                seals = 1 | 2 | 4 | 16
                assert fcntl.fcntl(fd, getattr(fcntl, "F_GET_SEALS", 1034)) & seals == seals
                sizes = [65535, 65536, 65537, PAGE, 0, 1, PAGE - 1, 101] * 2
                if version == "2":
                    assert os.pread(fd, 11, 0) == bytes(11)  # Robots used the pipe.
                    rolling(site, child, send, fd)
                # A full 32 MiB fits, then the next window gets a fresh budget.
                for wave, seq in enumerate((sizes, [PAGE] * 16, sizes[::-1])):
                    offset = 1 + 16 * wave
                    send([f"/slot/{offset + index}/{n}" for index, n in enumerate(seq)], jobs=4)
                    for index, n in enumerate(seq):
                        header = FRAME.unpack(child.stdout.read(FRAME.size))
                        assert header == (0, 200, 0, 0, 0, 0, n)
                        data = os.pread(fd, n, index * PAGE) if n >= 65536 else child.stdout.read(n)
                        assert data == bytes([offset + index]) * n
                    # Overwrite only once all the preceding frames have been consumed.
                    send([f"/chunked/{PAGE + 1}", "/truncated", "/duplicate/0", "/redirect"], jobs=4)
                    assert [frame(child.stdout) for _ in range(4)] == [
                        3, 1, 5, (302, b"", b"/unvisited", b"", b"", b"/redirect")]
                    # Legacy clients must continue to see the entire body on the pipe.
                    child.stdin.write(request([site.url + "/sized/65536"], jobs=1))
                    child.stdin.flush()
                    assert frame(child.stdout)[-1] == b"x" * 65536
                site.clients.clear()
                paths = ["/gzip", "/forbidden"]
                if version == "2":
                    paths.insert(0, "/slot/23/65536")
                send(paths)
                if version == "2":
                    assert FRAME.unpack(child.stdout.read(FRAME.size)) == (0, 200, 0, 0, 0, 0, 65536)
                    assert os.pread(fd, 65536, 0) == bytes([23]) * 65536
                assert child.wait(timeout=5) == 1
                assert child.stdout.read() == child.stderr.read() == b""
                assert [p for p, _, _ in site.clients] == paths[:-1]
        finally:
            timer.cancel()
            if child.poll() is None:
                child.kill()

    rows = [b"BSM1 17 100 2097152 1", b"BSM1 1 100 524288 1", b"BSM1 1 100 2097152 0",
            b"BSM1 1 100 2097152 17", b"BSM1 1 100 2097152 1 x"]
    if version == "1":
        rows.append(b"BSM2 2 100 2097152 1")  # Not offered.
    else:
        rows = [b"BSM2 1 100 2097152 1", b"BSM2 17 100 2097152 1", b"BSM2 2 100 2097152 3",
                b"BSM2 2 100 524288 1", b"BSM2 2 100 2097152 0", b"BSM2 2 100 2097152",
                b"BSM2 2 100 2097152 1 x", b"BSM2 2 100 2097152 01", b"BSM20 2 100 2097152 1"]
    for row in rows:
        site.clients.clear()
        # Warm up with a valid batch, so sharing is eligible before testing its grammar.
        warm = request([site.url + "/ok"])
        bad = row + b"\n" + (site.url.encode() + b"/invalid\n") * int(row.split()[1])
        result = subprocess.run([binary], input=warm + bad, env=env, capture_output=True, timeout=5)
        assert result.returncode == 1 and result.stderr == b""
        assert result.stdout == FRAME.pack(0, 200, 0, 0, 0, 0, 3) + b"/ok"
        assert [p for p, _, _ in site.clients] == ["/ok"]


if __name__ == "__main__":
    if sys.argv[1] == "--small-limit":
        small_limit(sys.argv[2])
    if sys.argv[1] == "--occupied":
        os.dup2(0, 3)
        os.execv(sys.argv[2], [sys.argv[2]])
    with tls_server(ColoredSlots) as local:
        worker = str(Path(sys.argv[1]).resolve(strict=True))
        fallback(worker, local)
        check(worker, local, "1")
        check(worker, local, "2")
    print("BSM1 and BSM2 framing, seals, bounds, slot reuse and backoff checks passed")
