"""Check ordered BSI1 replies against a loopback HTTPS origin."""

from pathlib import Path
import subprocess
import sys
import threading

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pool.test import FRAME, ROBOTS, environment, frame, request, tls_server


def incremental(urls, jobs):
    return request(urls, jobs=jobs).replace(b"BSW1 ", b"BSI1 ", 1)


def check_framing(binary, site):
    # Supply every URL so that premature EOF cannot mask an accepted header.
    malformed = []
    for header in ("BSI1 1 1 2097152 1", "BSI1 17 1 2097152 1", "BSI1 2 1 2097152 3",
                   "BSI1 2 1 524288 1", "BSI1 2 1 2097152 0", "BSI1 2 1 2097152",
                   "BSI1 2 1 2097152 1 x"):
        count = int(header.split()[1])
        malformed.append((header + "\n" + (site.url + "/invalid\n") * count).encode())
    malformed.append(incremental([site.url + "/ok", site.url + "/bad"], jobs=1)[:-1])
    for data in malformed:
        proc = subprocess.run([binary], input=data, env=environment(CURL_CA_BUNDLE=site.ca),
                              capture_output=True, timeout=5)
        assert proc.returncode == 1 and proc.stdout == proc.stderr == b"", data
    assert not site.clients


def check_windows(binary, site):
    url = site.url
    env = environment(CURL_CA_BUNDLE=site.ca, SPIDER_POOL_MEMFD="1")
    with subprocess.Popen([binary], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, env=env) as child:
        timer = threading.Timer(30, child.kill)
        timer.start()
        try:
            def send(data):
                child.stdin.write(data)
                child.stdin.flush()

            # Switch from a large refill window to short incremental windows.
            send(request([url + "/robots.txt"], limit=ROBOTS))
            assert frame(child.stdout)[-1] == b"/robots.txt"
            send(request([url + "/warm"] * 17, jobs=4))
            for _ in range(17):
                assert frame(child.stdout)[-1] == b"/warm"

            # The second response cannot finish until the parent sees the first,
            # even with one slot or when the entire window fits in the active set.
            for width, jobs in ((2, 1), (4, 4), (16, 4)):
                site.release.clear()
                paths = ["/prefix", "/barrier"] + [f"/short/{i}" for i in range(width - 2)]
                send(incremental([url + path for path in paths], jobs))
                for i, path in enumerate(paths):
                    assert frame(child.stdout) == (200, b"", b"", b"", b"", path.encode())
                    if i == 0:
                        site.release.set()
                send(request([url + "/fixed"], jobs=1))
                assert frame(child.stdout)[-1] == b"/fixed"

            # Even with a shared store available, BSI1 sends large bodies on the pipe.
            send(incremental([url + "/sized/65536", url + "/truncated"], jobs=1))
            assert frame(child.stdout)[-1] == b"x" * 65536
            assert frame(child.stdout) == 1
            child.stdin.close()
            assert child.wait(timeout=5) == 0
            assert child.stdout.read() == child.stderr.read() == b""
        finally:
            timer.cancel()
            if child.poll() is None:
                child.kill()


def check_backoff(binary, site):
    # A flushed prefix survives backoff, but the queued GET must never start.
    site.clients.clear()
    paths = ["/first-ok", "/gzip", "/forbidden"]
    data = incremental([site.url + path for path in paths], jobs=1)
    proc = subprocess.run([binary], input=data, env=environment(CURL_CA_BUNDLE=site.ca),
                          capture_output=True, timeout=5)
    assert proc.returncode == 1 and not proc.stderr
    assert proc.stdout == FRAME.pack(0, 200, 0, 0, 0, 0, 9) + b"/first-ok"
    assert [path for path, _, _ in site.clients] == paths[:2]


if __name__ == "__main__":
    binary = str(Path(sys.argv[1]).resolve(strict=True))
    with tls_server() as site:
        check_framing(binary, site)
        check_windows(binary, site)
        check_backoff(binary, site)
    print("BSI1 framing, ordered flush and backoff checks passed")
