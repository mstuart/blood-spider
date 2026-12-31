"""Linux-only BSM1 protocol checks. Run python3 -I -B pool/store.py ./spider-pool."""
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
    for setting in (None, "", "01", "yes", " 1", "1"):
        env = environment(CURL_CA_BUNDLE=site.ca)
        if setting is None:
            env.pop("SPIDER_POOL_MEMFD", None)
        else:
            env["SPIDER_POOL_MEMFD"] = setting
        site.clients.clear()
        # A valid opt-in must still fall back to the pipe under a 1 MiB file limit.
        cmd = [binary]
        if setting == "1":
            cmd = [sys.executable, "-I", "-B", __file__, "--small-limit", binary]
        wire = request([site.url + "/ok"]) + request([site.url + "/sized/65536"], jobs=1)
        denied = request([site.url + "/forbidden"], jobs=1).replace(b"BSW1 ", b"BSM1 ", 1)
        result = subprocess.run(cmd, input=wire + denied, env=env,
                                capture_output=True, timeout=5)
        assert result.returncode == 1 and result.stderr == b""
        expected = b"".join(FRAME.pack(0, 200, 0, 0, 0, 0, len(data)) + data
                            for data in (b"/ok", b"x" * 65536))
        assert result.stdout == expected
        assert [p for p, _, _ in site.clients] == ["/ok", "/sized/65536"]


def check(binary, site):
    env = environment(CURL_CA_BUNDLE=site.ca, SPIDER_POOL_MEMFD="1")
    with subprocess.Popen([binary], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, env=env) as child:
        timer = threading.Timer(20, child.kill)
        timer.start()
        try:
            def send(paths):
                urls = [site.url + path for path in paths]
                child.stdin.write(request(urls, jobs=1).replace(b"BSW1 ", b"BSM1 ", 1))
                child.stdin.flush()

            child.stdin.write(request([site.url + "/robots.txt"], limit=ROBOTS))
            child.stdin.flush()
            assert frame(child.stdout)[-1] == b"/robots.txt"
            path = Path(f"/proc/{child.pid}/fd/3")
            assert os.readlink(path) == "/memfd:spider-bsm1 (deleted)"
            with path.open("rb") as store:
                fd = store.fileno()
                assert os.fstat(fd).st_size == PAGE * 16
                assert os.fstat(fd).st_mode & 0o777 == 0o400
                # Linux F_SEAL_SEAL, F_SEAL_SHRINK, F_SEAL_GROW, F_SEAL_FUTURE_WRITE.
                seals = 1 | 2 | 4 | 16
                assert fcntl.fcntl(fd, getattr(fcntl, "F_GET_SEALS", 1034)) & seals == seals
                sizes = [65535, 65536, 65537, PAGE, 0, 1, PAGE - 1, 101] * 2
                for wave, seq in enumerate((sizes, sizes, sizes[::-1])):
                    offset = 1 + 16 * wave
                    send([f"/slot/{offset + index}/{n}" for index, n in enumerate(seq)])
                    for index, n in enumerate(seq):
                        header = FRAME.unpack(child.stdout.read(FRAME.size))
                        assert header == (0, 200, 0, 0, 0, 0, n)
                        data = os.pread(fd, n, index * PAGE) if n >= 65536 else child.stdout.read(n)
                        assert data == bytes([offset + index]) * n
                    # Overwrite only once all the preceding frames have been consumed.
                    send([f"/chunked/{PAGE + 1}", "/truncated", "/duplicate/0", "/redirect"])
                    assert [frame(child.stdout) for _ in range(4)] == [
                        3, 1, 5, (302, b"", b"/unvisited", b"", b"", b"/redirect")]
                    # Legacy clients must continue to see the entire body on the pipe.
                    child.stdin.write(request([site.url + "/sized/65536"], jobs=1))
                    child.stdin.flush()
                    assert frame(child.stdout)[-1] == b"x" * 65536
                site.clients.clear()
                send(["/gzip", "/forbidden"])
                assert child.wait(timeout=5) == 1
                assert child.stdout.read() == child.stderr.read() == b""
                assert [p for p, _, _ in site.clients] == ["/gzip"]
        finally:
            timer.cancel()
            if child.poll() is None:
                child.kill()

    for row in (b"BSM1 17 100 2097152 1", b"BSM1 1 100 524288 1", b"BSM1 1 100 2097152 0",
                b"BSM1 1 100 2097152 17", b"BSM1 1 100 2097152 1 x"):
        site.clients.clear()
        # Warm up with a valid batch, so BSM1 is eligible before testing its grammar.
        warm = request([site.url + "/ok"])
        bad = row + b"\n" + (site.url.encode() + b"/invalid\n") * int(row.split()[1])
        result = subprocess.run([binary], input=warm + bad, env=env, capture_output=True, timeout=5)
        assert result.returncode == 1 and result.stderr == b""
        assert result.stdout == FRAME.pack(0, 200, 0, 0, 0, 0, 3) + b"/ok"
        assert [p for p, _, _ in site.clients] == ["/ok"]


if __name__ == "__main__":
    if sys.argv[1] == "--small-limit":
        small_limit(sys.argv[2])
    with tls_server(ColoredSlots) as local:
        worker = str(Path(sys.argv[1]).resolve(strict=True))
        fallback(worker, local)
        check(worker, local)
    print("BSM1 framing, seals, bounds, slot reuse and backoff checks passed")
