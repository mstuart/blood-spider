"""Check redacted field coverage on real journal segments after the site goes offline."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from network import KeepAlive, server

BODY = {
    "/robots.txt": "User-agent: *\nAllow: /\n",
    "/": '<a href="/a">One</a><a href="/b">Two</a><a href="/c">Three</a><a href="/d">Four</a><a href="/e">Five</a>',
    "/a": "<article><b>private-a</b><i>47</i><em>47</em></article>",
    "/b": "<article><b>private-b</b><i>48</i><em>48</em></article>",
    "/c": "<article><b>private-c</b><i>54</i><em>49</em></article>",
    "/e": "<article><b>private-e</b><i>50</i><em>50</em></article>",
    "/d": "<article><b>private-d</b><i>56</i><em>56</em></article>" * 2,
}


class Site(KeepAlive):
    def do_GET(self):
        raw = BODY[self.path].encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


def test(executable, root):
    schema = root / "schema.json"
    schema.write_text(json.dumps({"rows": "article", "key": "sku", "fields": [
        {"name": "sku", "css": "b"}, {"name": "price", "css": "i", "type": "integer", "witness": "em"},
        {"name": "note", "css": "small", "required": False}]}))
    sample = root / "sample"
    full = root / "full"
    with server(Site) as host:
        for directory, limit in [(sample, 3), (full, 6)]:
            subprocess.run([executable, "crawl", host.url + "/", "--stream", "--journal", directory,
                            "--limit", str(limit), "--depth", "1", "--delay-ms", "0"],
                           stdout=subprocess.DEVNULL, timeout=15, check=True)

    def check(directory, expected, *args, spec=schema):
        proc = subprocess.run([executable, "audit", directory, "--schema", spec, *args],
                              env={**os.environ, "PATH": ""}, text=True, timeout=10, capture_output=True)
        assert proc.returncode == expected, (proc.returncode, proc.stdout, proc.stderr)
        assert "private-" not in proc.stdout and host.url not in proc.stdout
        if expected == 2:
            assert not proc.stdout
            return
        return json.loads(proc.stdout)

    data = check(sample, 0, "--min-coverage", "66")
    assert data["covered"] == 2 and data["pages"] == 3 and data["unmatched"] == 1
    assert data["pending"] == 3 and data["fields"][2]["absent"] == 2
    assert check(sample, 1, "--min-coverage", "67") == data
    check(sample, 2, "--min-coverage", "101")
    check(sample, 2, "--articles")
    check(sample, 2, spec=sample / "manifest.json")
    data = check(full, 1)
    assert data["pages"] == 6 and data["key_errors"] == 1 and data["pending"] == 0
    assert data["verified"] == 3 and data["rows"] == 4
    assert data["fields"][1]["conflict"] == 1 and data["review_pages"] == [3, 4]
    assert check(full, 1, "--min-coverage", "0") == data
    stats = root / "report.json"
    result = subprocess.run([executable, "export", full, "--schema", schema, "--stats", stats],
                            env={**os.environ, "PATH": ""}, text=True, timeout=10, capture_output=True)
    assert result.returncode == 1 and "saved page 4" in result.stderr, result
    assert host.url not in result.stderr and "private-" not in result.stderr
    keys = [json.loads(line)["key"] for line in result.stdout.splitlines()]
    assert keys == ["private-a", "private-b", "private-c", "private-e"], keys
    assert json.loads(stats.read_text())["succeeded"] == 6


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        test(Path(sys.argv[1]).resolve(), Path(tmp))
    print("Verified offline coverage, threshold boundaries, key conflicts and redaction")
