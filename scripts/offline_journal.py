"""Verify offline export from an existing, possibly unfinished, crawl journal."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading

from network import KeepAlive, server
from journal import seal_manifest


class Pages(KeepAlive):
    def do_GET(self):
        site = self.server
        with site.lock:
            site.visits[self.path] += 1
        if self.path == "/fail":
            if site.pause:
                site.started.set()
                site.release.wait(15)
            self.send_error(503)
            return
        name = "Harbor" if self.path == "/" else "Island"
        page = f"""<title>{name}</title>
        <script type="application/ld+json">{{"@type":"Product","name":"Map","sku":"M1"}}</script>
        <article><h1 id="title">{name}</h1>
        <p>The ferry leaves the pier at noon every day through October.</p></article>
        <a href="/fail">Closed</a><a href="/more?ref=1">More</a><a href="/pending">Next</a>"""
        data = (site.robots if self.path == "/robots.txt" else page).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def check(binary, folder, site):
    directory = folder / "journal"
    manifest = directory / "manifest.json"
    stats = folder / "stats.json"
    schema = folder / "schema.json"
    # No curl, node, or other helpers on PATH. Record any attempted requests.
    env = dict(os.environ, HOME=str(folder), PATH=str(folder))
    site.pause = False

    def run(*args, status=0):
        site.visits.clear()
        result = subprocess.run([binary, *args], env=env, cwd=folder,
                                capture_output=True, text=True, timeout=12)
        assert result.returncode == status, (args, result.returncode, result.stderr)
        if args[0] == "export":
            assert not site.visits, site.visits
            assert site.url not in result.stderr and "private.jar" not in result.stderr
        if status == 2:
            assert not result.stdout, result.stdout[:120]
        return [json.loads(line) for line in result.stdout.splitlines()]

    def export(*args, status=0):
        return run("export", directory, *args, status=status)

    export(status=2)
    assert not directory.exists()
    # The initial manifest is durable even if the first request fails.
    empty = folder / "empty"
    run("crawl", site.url + "/fail", "--stream", "--journal", empty,
        "--retries", "0", "--delay-ms", "0", status=2)
    assert not run("export", empty, "--stats", stats, status=1)
    assert json.loads(stats.read_text()) == dict(attempted=0, succeeded=0, pending=1,
                                                failed=0, failures=[], skipped=0)

    # Completed journals without filters continue to omit the filter field.
    plain = folder / "plain"
    finished = run("crawl", site.url + "/", "--stream", "--journal", plain, "--depth", "0")
    assert "filters" not in json.loads((plain / "manifest.json").read_bytes())
    assert run("export", plain) == finished

    crawl = ["crawl", site.url + "/", "--stream", "--journal", directory, "--depth", "1",
             "--delay-ms", "0", "--retries", "0", "--keep-going", "--drop-query", "ref"]
    pages = run(*crawl, "--limit", "1")
    assert len(pages) == 1 and site.visits == {"/robots.txt": 1, "/": 1}
    original = manifest.read_bytes()
    assert json.loads(original)["queue"][2]["original"].endswith("/more?ref=1")
    assert original == seal_manifest(original)
    assert json.loads(original)["version"] == 4
    # This edit still passes structural validation. In an unsealed manifest the
    # next child would be counted as skipped without ever requesting it.
    for changed in [original.replace(b'"cursor":1', b'"cursor":2'),
                    original.replace(b'/pending"', b'/another"'),
                    original.replace(b'"version":4', b'"version":2'),
                    original.split(b',"manifest_sha256":')[0] + b'}']:
        assert changed != original
        manifest.write_bytes(changed)
        export(status=2)
        run(*crawl, "--resume", status=2)
        assert not site.visits and manifest.read_bytes() == changed
    # These paths would prevent a live resume. The reader only needs the journal.
    inert = original.replace(b'"cookies":""', b'"cookies":"private.jar"').replace(
        b'"renderer":""', b'"renderer":"absent.mjs"')
    assert inert != original
    manifest.write_bytes(seal_manifest(inert))
    orphan = directory / "page-3.json"
    orphan.write_text("uncommitted")
    before = {p.name: (p.stat().st_mtime_ns, p.read_bytes()) for p in directory.glob("*.json")}
    assert export("--stats", stats) == pages
    assert json.loads(stats.read_text()) == dict(attempted=1, succeeded=1, pending=3,
                                                failed=0, failures=[], skipped=0)
    assert export("--css", "h1", "--attr", "id")[0]["data"] == {"value": "title"}
    assert export("--xpath", "//h1")[0]["data"] == {"value": "Harbor"}
    assert export("--articles")[0]["article"]["title"] == "Harbor"
    assert export("--discover")[0]["discovery"]["items"][0]["name"] == "Map"
    assert not export("--css", "footer", status=1)
    schema.write_text('{"fields":[{"name":"name","css":"h1"}]}')
    assert export("--schema", schema)[0]["data"] == {"name": "Harbor"}
    schema.write_text('{"fields":[{"name":"missing","css":"footer"}]}')
    assert export("--schema", schema, status=1)[0]["ok"] is False
    for args in [("--stats", manifest), ("--stats", directory / "page-0.json"),
                 ("--cookies", "private.jar"), ("--renderer", "absent.mjs"),
                 ("--resume",), ("--css", "["), ("--css", "a", "--articles")]:
        export(*args, status=2)
    assert before == {p.name: (p.stat().st_mtime_ns, p.read_bytes()) for p in directory.glob("*.json")}

    # Reject inconsistent options and pending visits before yielding the seed.
    for old, new in [(b'"version":4', b'"version":1'), (b'"depth":1', b'"depth":33'),
                     (b'"follow":""', b'"follow":"["'), (b'"cursor":1', b'"cursor":5'),
                     (b'/pending"', b'/pending#bad"'),
                     (b'"ref"', b'"bad key"'), (b'/more?ref=1', b'/other?ref=1')]:
        altered = original.replace(old, new, 1)
        assert altered != original
        manifest.write_bytes(seal_manifest(altered))
        export(status=2)
    # Read a legacy v2 journal without changing it. Upgrade only when new
    # work commits. A crash before this point leaves the old layout readable.
    legacy = original.split(b',"manifest_sha256":')[0].replace(b'"version":4', b'"version":2', 1) + b'}'
    manifest.write_bytes(legacy)
    assert export() == pages and manifest.read_bytes() == legacy
    orphan.unlink()

    # While a writer owns the lock, its previous manifest is off limits.
    site.pause = True
    site.started = threading.Event()
    site.release = threading.Event()
    with subprocess.Popen([binary, *crawl, "--resume", "--limit", "3", "--jobs", "1"],
                          env=env, cwd=folder, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          text=True) as writer:
        try:
            assert site.started.wait(10)
            export(status=2)
        finally:
            site.release.set()
        out, err = writer.communicate(timeout=12)
        assert writer.returncode == 1, err
    expected = [json.loads(line) for line in out.splitlines()]
    assert [p["url"] for p in expected] == [site.url + "/", site.url + "/more"]
    assert export("--stats", stats, status=1) == expected
    assert json.loads(stats.read_text()) == dict(attempted=3, succeeded=2, pending=1,
        failed=1, failures=[dict(index=1, depth=1, kind="http", status=503)], skipped=0)

    # A missing or corrupt final segment suppresses even the first valid page.
    last = directory / "page-2.json"
    data = last.read_bytes()
    good = manifest.read_bytes()
    assert good == seal_manifest(good) and json.loads(good)["version"] == 4
    last.unlink()
    export(status=2)
    last.write_bytes(data.replace(b"Island", b"Cliffs"))
    last.chmod(0o600)
    export(status=2)
    broken = data.replace(b'"status":200', b'"status":206')
    assert broken != data
    last.write_bytes(broken)
    manifest.write_bytes(seal_manifest(good.replace(hashlib.sha256(data).hexdigest().encode(),
                                                    hashlib.sha256(broken).hexdigest().encode())))
    export(status=2)
    manifest.write_bytes(good)
    last.write_bytes(data)
    if os.name != "nt":
        for target in (last, manifest, directory):
            saved = folder / "saved"
            target.rename(saved)
            target.symlink_to(saved, target_is_directory=saved.is_dir())
            export(status=2)
            target.unlink()
            saved.rename(target)
            mode = target.stat().st_mode
            target.chmod(mode | 0o040)
            export(status=2)
            target.chmod(mode)
    assert export(status=1) == expected


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp, server(Pages) as fixture:
        check(Path(sys.argv[1]).resolve(strict=True), Path(temp), fixture)
    print("Verified offline journal exports, lock exclusion, integrity checks and pending work")
