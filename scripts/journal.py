"""Exercise segmented crawl checkpoints and recovery on loopback."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading

from network import KeepAlive, server
from stream_limits import LargePages, PATHS

def seal_manifest(data):
    """Recalculate a checkpoint checksum when testing a separate semantic invariant."""
    import re
    bare, count = re.subn(rb',"manifest_sha256":"[0-9a-f]{64}"}$', b'}', data)
    assert count == 1
    return bare[:-1] + b',"manifest_sha256":"' + hashlib.sha256(bare).hexdigest().encode() + b'"}'


PAGES = {
    "/robots.txt": "User-agent: *\nAllow: /\n",
    "/": '<a href="/a">A</a><a href="/b">B</a><a href="/c">C</a>',
    "/a": "<p>a</p>",
    "/b": "<p>b</p>",
    "/c": "<p>c</p>",
    "/next": '<a rel=next href="/a">More</a>',
}


class Pages(KeepAlive):
    def do_GET(self):
        site = self.server
        with site.lock:
            site.visits[self.path] += 1
        if self.path == "/b" and site.pause:
            site.ready.set()
            if not site.resume.wait(10):
                self.send_error(500)
                return
        if self.path == "/b" and site.busy:
            self.send_error(503)
            return
        data = PAGES[self.path].encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def command(site, path, directory, *flags):
    return [EXE, "crawl", site.url + path, "--depth", "1", "--delay-ms", "0",
            "--retries", "0", "--stream", "--journal", directory, *flags]


def run(site, path, directory, *flags, status=0):
    site.visits.clear()
    result = subprocess.run(command(site, path, directory, *flags), text=True,
                            env=ENV, timeout=90, capture_output=True)
    assert result.returncode == status, (flags, result.returncode, result.stderr, site.visits)
    return [json.loads(line) for line in result.stdout.splitlines()]


def reject(site, directory, *flags):
    assert not run(site, "/", directory, *flags, status=2)
    assert not site.visits, site.visits


def check_state(site, path):
    for version, filters in [(1, []), (3, ["--allow-path", "/"])]:
        def crawl(*flags, status=0):
            site.visits.clear()
            result = subprocess.run([EXE, "crawl", site.url + "/", "--depth", "1",
                                     "--delay-ms", "0", "--stream", "--state", path, *filters, *flags],
                                    env=ENV, timeout=15, capture_output=True)
            assert result.returncode == status, (flags, result, site.visits)
            return [json.loads(line) for line in result.stdout.splitlines()]

        seed = crawl("--limit", "1")
        saved = path.read_bytes()
        # A cursor change can pass structural checks yet silently skip every child.
        for changed in [saved.replace(b'"cursor":1', b'"cursor":4'),
                        saved.replace(b'>A</a>', b'>X</a>'),
                        saved.replace(b'/a"', b'/d"', 1),
                        saved.replace(b'"version":5', f'"version":{version}'.encode()),
                        saved.split(b',"manifest_sha256":')[0] + b'}']:
            assert changed != saved
            path.write_bytes(changed)
            assert not crawl("--resume", status=2)
            assert not site.visits and path.read_bytes() == changed
        assert saved == seal_manifest(saved)

        # Legacy files remain readable. Only a newly committed wave upgrades them.
        legacy = saved.split(b',"manifest_sha256":')[0] + b'}'
        legacy = legacy.replace(b'"version":5', f'"version":{version}'.encode(), 1)
        path.write_bytes(legacy)
        assert crawl("--resume", "--limit", "1") == seed
        assert not site.visits and path.read_bytes() == legacy
        rows = crawl("--resume")
        assert site.visits == {"/robots.txt": 1, "/a": 1, "/b": 1, "/c": 1}
        assert [row["url"] for row in rows] == [site.url + p for p in ("/", "/a", "/b", "/c")]
        upgraded = path.read_bytes()
        assert json.loads(upgraded)["version"] == 5 and upgraded == seal_manifest(upgraded)
        assert crawl("--resume") == rows and not site.visits


def check_commit(folder):
    with server(Pages) as site:
        site.pause = site.busy = False
        check_state(site, folder / "state.json")
        site.busy = True
        directory = folder / "crawl"
        first = run(site, "/", directory, status=2)
        assert [p["url"] for p in first] == [site.url + "/"]
        manifest = directory / "manifest.json"
        previous = manifest.read_bytes()
        assert json.loads(previous)["cursor"] == 1
        reject(site, directory)
        reject(site, directory, "--resume", "--follow", "a")
        reject(site, directory, "--resume", "--paginate")
        reject(site, directory, "--resume", "--state", folder / "other")
        reject(site, directory, "--resume", "--cookies", directory / "page-1.json")
        assert manifest.read_bytes() == previous

        # Fail publication of the second page in the wave after the first
        # segment has been synced. The earlier manifest remains authoritative.
        site.busy = False
        blocked = directory / "page-2.json"
        blocked.mkdir()
        assert run(site, "/", directory, "--resume", status=2) == first
        assert (directory / "page-1.json").exists()
        assert manifest.read_bytes() == previous
        blocked.rmdir()

        # A second session cannot read or publish while the first holds the lock.
        site.pause = True
        site.ready = threading.Event()
        site.resume = threading.Event()
        site.visits.clear()
        with subprocess.Popen(command(site, "/", directory, "--resume"), env=ENV,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as active:
            try:
                assert site.ready.wait(10)
                assert "/" not in site.visits and "/b" in site.visits
                assert not run(site, "/", directory, "--resume", status=2)
                assert manifest.read_bytes() == previous
            finally:
                site.resume.set()
            output, errors = active.communicate(timeout=15)
            assert active.returncode == 0, errors
        rows = [json.loads(line) for line in output.splitlines()]
        assert [p["url"] for p in rows] == [site.url + path for path in ("/", "/a", "/b", "/c")]
        assert run(site, "/", directory, "--resume") == rows
        assert not site.visits
        assert json.loads(manifest.read_bytes())["pages"] == []
        check_invalid(site, directory, folder)

        pager = folder / "pager"
        assert len(run(site, "/next", pager, "--paginate", "--limit", "1")) == 1
        assert not run(site, "/next", pager, "--resume", status=2)
        assert not site.visits
        assert len(run(site, "/next", pager, "--resume", "--paginate")) == 2
        assert site.visits == {"/robots.txt": 1, "/a": 1}


def check_invalid(site, directory, folder):
    manifest = directory / "manifest.json"
    last = directory / "page-3.json"
    original = manifest.read_bytes()
    data = last.read_bytes()
    last.write_bytes(data.replace(b"<p>c", b"<p>d"))
    reject(site, directory, "--resume")
    # Even a matching checksum does not make an invalid response valid.
    wrong = data.replace(b'"status":200', b'"status":206')
    assert wrong != data
    last.write_bytes(wrong)
    digest = hashlib.sha256(wrong).hexdigest().encode()
    manifest.write_bytes(seal_manifest(original.replace(hashlib.sha256(data).hexdigest().encode(), digest)))
    reject(site, directory, "--resume")
    manifest.write_bytes(original)
    last.write_bytes(data)
    if os.name != "nt":
        for target in (manifest, last, directory):
            saved = folder / "saved"
            target.rename(saved)
            target.symlink_to(saved, target_is_directory=saved.is_dir())
            reject(site, directory, "--resume")
            target.unlink()
            saved.rename(target)
            assert target.stat().st_mode & 0o077 == 0
            mode = target.stat().st_mode
            target.chmod(mode | 0o040)
            reject(site, directory, "--resume")
            target.chmod(mode)
    last.unlink()
    reject(site, directory, "--resume")


def check_large(directory):
    with server(LargePages) as site:
        flags = ("--css", "h1", "--jobs", "4")
        first = run(site, PATHS[0], directory, *flags, "--limit", "31")
        assert len(first) == 31
        rows = run(site, PATHS[0], directory, *flags, "--resume")
        assert site.visits == dict.fromkeys(["/robots.txt", *PATHS[31:]], 1), site.visits
        assert [row["data"]["value"] for row in rows] == PATHS
        assert run(site, PATHS[0], directory, *flags, "--resume") == rows
        assert not site.visits
        assert (directory / "manifest.json").stat().st_size < 65536
        assert len(list(directory.glob("page-*.json"))) == len(PATHS)


if __name__ == "__main__":
    EXE = Path(sys.argv[1]).resolve(strict=True)
    ENV = dict(os.environ, NO_PROXY="*", no_proxy="*")
    with tempfile.TemporaryDirectory() as temp:
        check_commit(Path(temp))
        check_large(Path(temp) / "large")
    print("Verified journal recovery, locking, validation, pagination and 34 MiB replay")
