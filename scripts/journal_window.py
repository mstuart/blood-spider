"""Check journal publication, ordered restart and offline replay with the real CLI."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading

sys.path.insert(0, str(Path(__file__).resolve().parent))
from window import Fixture, origin


class Pages(Fixture):
    def respond(self, site, path):
        status = 200
        body = f"<h1>{path}</h1>"
        if path == "/robots.txt":
            body = "User-agent: *\n" + ("Disallow: /ban\n" if site.restrict else "Allow: /\n")
        elif path == "/":
            body += "".join(f'<a href="/{p}">go</a>' for p in ("a", "missing", "ban", "b", "last"))
        elif path == "/gated":
            body += "".join(f'<a href="/part-{i}">go</a>' for i in range(1, site.window + 1))
        elif path == f"/part-{getattr(site, 'window', 0)}" and not site.last.is_set():
            site.first.set()
            if not site.last.wait(25):
                return
        elif path == "/only":
            body += '<a href="/ban">go</a>'
        elif path == "/a":
            # A later response completes before the first child.
            site.overlap = site.last.wait(5)
            body += '<a href="/deep">go</a><a href="/last">duplicate</a>'
        elif path == "/missing":
            status = 404
        elif path == "/b":
            status = 302
        data = body.encode()
        self.send_response(status)
        if status == 302:
            self.send_header("Location", "/target")
        self.send_header("Content-Type", "text/plain" if path == "/robots.txt" else "text/html")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
        if path == "/missing":
            site.last.set()


def run(site, cmd, code=0):
    site.clients = []
    result = subprocess.run(cmd, capture_output=True, env=site.env, timeout=30)
    paths = sorted(path for path, *_ in site.clients)
    assert result.returncode == code, (cmd, result.stderr, paths)
    return result.stdout, paths


def urls(site, output):
    return [json.loads(line)["url"].removeprefix(site.url) for line in output.splitlines()]


def check(site, binary, pool, schedule, tmp):
    directory, stats = tmp / "crawl", tmp / "stats"
    manifest = directory / "manifest.json"
    cmd = [binary, "crawl", site.url + "/", "--stream", "--journal", directory,
           "--depth", "2", "--jobs", "2", "--window", "17" if pool else "4",
           "--delay-ms", "0", "--retries", "0", "--stats", stats, *schedule]
    if pool:
        cmd.extend(["--https-pool", pool])
    site.restrict = site.overlap = False
    site.last.clear()
    seed, paths = run(site, [*cmd, "--limit", "1"])
    assert paths == ["/", "/robots.txt"] and urls(site, seed) == ["/"]
    previous = manifest.read_bytes()
    # Change robots after discovery. Refuse publication of the redirect's
    # page, with the prior visit skipped and a later page already queued.
    site.restrict = True
    blocked = directory / "page-4.json"
    blocked.mkdir()
    stats.write_text("prior")
    resume = [*cmd, "--resume"]
    partial, paths = run(site, resume, code=2)
    blocked.rmdir()
    assert site.overlap and "/ban" not in paths and "/target" in paths, paths
    assert stats.read_text() == "prior"
    state = json.loads(manifest.read_bytes())
    if schedule:
        assert urls(site, partial) == ["/", "/a"]
        assert state["cursor"] == state["attempts"] == 3
        assert state["queue"][-1]["url"] == site.url + "/deep"
    else:
        assert partial == seed and manifest.read_bytes() == previous
    assert not any(v["attempted"] for v in state["queue"][state["cursor"]:])
    assert run(site, [binary, "export", directory]) == (partial, [])

    # The total limit counts /missing but not the newly prohibited /ban.
    limited, paths = run(site, [*resume, "--limit", "4"])
    expected = ["/robots.txt", "/b", "/target"]
    if not schedule:
        expected.extend(["/a", "/missing"])
    assert paths == sorted(expected), paths
    assert urls(site, limited) == ["/", "/a", "/target"]
    assert json.loads(stats.read_bytes()) == dict(attempted=4, succeeded=3, skipped=1,
                                                 pending=2, failed=0, failures=[])
    final, paths = run(site, resume)
    assert paths == ["/deep", "/last", "/robots.txt"], paths
    assert urls(site, final) == ["/", "/a", "/target", "/last", "/deep"]
    assert run(site, resume) == (final, [])
    assert run(site, [binary, "export", directory]) == (final, [])

    # No replies arrive to trigger a commit when robots excludes the whole level.
    cmd[2], cmd[5] = site.url + "/only", tmp / "only"
    site.restrict = False
    only, _ = run(site, [*cmd, "--limit", "1"])
    site.restrict = True
    assert run(site, [*cmd, "--resume"]) == (only, ["/robots.txt"])
    assert json.loads(stats.read_bytes())["pending"] == 0
    assert run(site, [*cmd, "--resume"]) == (only, [])


def interrupted_https(site, binary, pool, tmp, window=17):
    """Lose the CLI while the helper still owes the final frame."""
    site.window = window
    site.restrict = False
    site.first.clear()
    site.last.clear()
    directory = tmp / "incremental"
    cmd = [binary, "crawl", site.url + "/gated", "--stream", "--journal", directory,
           "--depth", "1", "--limit", str(window + 1), "--jobs", "1", "--window", str(window),
           "--https-pool", pool, "--rolling", "--delay-ms", "0", "--retries", "0",
           "--timeout-ms", "30000"]
    expected = ["/gated"] + [f"/part-{i}" for i in range(1, window + 1)]
    # Drain the prefix without relying on the size of the stdout pipe.
    rows = []
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=site.env) as proc:
        def collect():
            for _ in range(window):
                rows.append(proc.stdout.readline())

        reader = threading.Thread(target=collect)
        reader.start()
        try:
            assert site.first.wait(12), "the worker never reached the last request"
            reader.join(8)
            assert not reader.is_alive(), "a pending HTTPS response blocked the completed prefix"
            assert urls(site, b"".join(rows)) == expected[:-1]
            state = json.loads((directory / "manifest.json").read_bytes())
            assert state["cursor"] == state["attempts"] == window
            assert not state["queue"][-1]["attempted"]
            assert proc.poll() is None
        finally:
            proc.kill()
            site.last.set()
            proc.wait(timeout=10)
            reader.join(5)
    # Verify disk state before allowing the resumed CLI to touch it.
    assert run(site, [binary, "export", directory]) == (b"".join(rows), [])
    final, paths = run(site, [*cmd, "--resume"])
    assert paths == sorted(["/robots.txt", expected[-1]]), paths
    assert urls(site, final) == expected and final.startswith(b"".join(rows))
    assert run(site, [binary, "export", directory]) == (final, [])
    assert run(site, [*cmd, "--resume"]) == (final, [])


if __name__ == "__main__":
    binary = Path(sys.argv[1]).resolve(strict=True)
    pools = [None, *(Path(p).resolve(strict=True) for p in sys.argv[2:])]
    for pool in pools:
        with origin(bool(pool), Pages) as site:
            schedules = [[], ["--rolling"]]
            if not pool:
                schedules.append(["--rolling-per-worker"])
            for schedule in schedules:
                with tempfile.TemporaryDirectory() as folder:
                    check(site, binary, pool, schedule, Path(folder))
            if pool:
                for window in (2, 4, 16, 17):
                    with tempfile.TemporaryDirectory() as folder:
                        interrupted_https(site, binary, pool, Path(folder), window)
    print("Window journal recovery, ordering, attempt counts and offline replay passed")
