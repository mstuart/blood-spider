#!/usr/bin/env python3
"""Exercise the live browser against two ephemeral loopback origins."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time

from browser_collections import check_collections, fixture
from browser_smart import check_smart

ROOT = Path(__file__).resolve().parents[1]
RULES = """User-agent: *
Disallow: /
User-agent: BloodSpider
Disallow: /private
Allow: /private/app.js$
Disallow: /*secret$
User-agent: bloodspider
Disallow: /api?no
Crawl-delay: 0.05
"""


class Site(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        self.server.requests.append(self.path)
        self.send_error(405)

    def do_GET(self):
        self.server.requests.append(self.path)
        self.server.times.append(time.monotonic())
        remote = self.server.remote
        if self.path == "/robots.txt":
            assert not self.headers.get("Cookie")

        def send(body="", mime="text/html", status=200, **headers):
            self.send_response(status)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            for name, value in headers.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body.encode())

        if self.path == "/robots.txt":
            return send(self.server.rules, "text/plain", self.server.robots_status)
        body = fixture(self.path, remote)
        if body is not None:
            return send(body)
        if self.path == "/partial":
            return send("<h1>Incomplete", status=206)
        if self.path == "/start":
            return send(status=302, Location="/form", **{"Set-Cookie": "item=pen; HttpOnly; Path=/"})
        if self.path == "/escape":
            return send(status=302, Location=remote + "/trap")
        if self.path == "/excluded":
            return send(status=302, Location="/%70rivate")
        if self.path == "/form":
            return send(f"""<!doctype html><body style="height:2000px">
                <input id="q"><button>Go</button><h1>Loading</h1>
                <img src="/large.jpg">
                <script src="/private/app.js"></script>
                <script src="{remote}/trap"></script>
                <script src="/private/block.js"></script>
                <script src="/excluded"></script>
                <script src="/escape"></script>
                <script>fetch('/mutate', {{method:'POST'}}).catch(()=>{{}})</script>""")
        if self.path == "/private/app.js":
            return send("""
                localStorage.setItem('color', 'blue');
                const heading = document.querySelector('h1');
                document.querySelector('button').onclick = async () => {
                  const api = await fetch('/api');
                  const data = await api.json();
                  const xhr = new XMLHttpRequest();
                  xhr.open('GET', '/note');
                  xhr.onload = () => {
                    heading.textContent = document.querySelector('input').value + ' ' +
                      data.name + ' ' + xhr.responseText;
                    heading.className = 'done';
                  };
                  xhr.send();
                };
                window.onscroll = () => document.body.className = 'scrolled';
                for (const path of ['/test-secret', '/api?no=1']) fetch(path).catch(()=>{});
                """, "text/javascript")
        if self.path == "/api":
            return send('{"name":"ink"}', "application/json")
        if self.path == "/note":
            return send("✓", "text/plain")
        if self.path == "/session":
            label = "shared" if self.headers.get("Cookie") == "item=pen" else "new"
            return send(f"""<h1>{label}</h1><p></p>
                <script>document.querySelector("p").textContent = localStorage.color || "-"</script>""")
        if self.path == "/filters":
            return send("""<!doctype html>
                <select multiple id="topics">
                  <option value="undefined" selected>All</option>
                  <option value="red">blue</option>
                  <option value="blue">Blue ink</option>
                  <optgroup disabled><option value="black">Black ink</option></optgroup>
                </select>
                <output></output>
                <script>
                  const topics = document.querySelector('#topics');
                  const events = document.querySelector('output');
                  topics.oninput = () => events.textContent += 'input ';
                  topics.onchange = () => {
                    const selected = [...topics.selectedOptions].map(option => option.value);
                    events.textContent += selected.join(',') + '/';
                  };
                  setTimeout(() => {
                    topics.querySelector('optgroup').disabled = false;
                    topics.add(new Option('Green ink', 'green'));
                  }, 150);
                </script>""")
        if self.path == "/dynamic":
            return send("""<!doctype html>
                <button id="menu">Options</button>
                <div id="filters" hidden>
                  <select><option value="all">All</option><option value="blue">Blue ink</option></select>
                  <input type="checkbox" id="stock">
                  <button id="apply" disabled>Apply</button>
                </div>
                <h1 data-status="busy">Loading</h1>
                <ul><li data-id="1">One</li><li>Two</li></ul>
                <script>
                  const apply = document.querySelector('#apply');
                  document.querySelector('#menu').onmouseenter = () => {
                    document.querySelector('#filters').hidden = false;
                  };
                  document.querySelector('#stock').onchange = () => setTimeout(() => {
                    apply.disabled = !document.querySelector('#stock').checked;
                  }, 120);
                  apply.onclick = () => {
                    const color = document.querySelector('select').value;
                    sessionStorage.setItem('choice', color);
                    fetch('/mutate', { method: 'POST' }).catch(() => {});
                    setTimeout(() => {
                      const heading = document.createElement('h1');
                      heading.textContent = 'Showing ' + color;
                      document.querySelector('h1').replaceWith(heading);
                      setTimeout(() => heading.dataset.status = 'ready', 120);
                    }, 120);
                  };
                </script>""")
        if self.path == "/tab":
            return send("""<p></p><script>
                const visits = Number(sessionStorage.visits || 0) + 1;
                sessionStorage.visits = visits;
                document.querySelector('p').textContent = (sessionStorage.choice || 'new') + visits;
                </script>""")
        if self.path == "/large":
            return send("<p>" + "x" * 262145 + "</p>")
        if self.path == "/stuck":
            return send("<script>while(true){}</script>")
        self.send_error(403)


def main():
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python3 scripts/browser.py ./spider | --adapter-only")
    binary = None if sys.argv[1] == "--adapter-only" else str(Path(sys.argv[1]).resolve(strict=True))
    command = [binary, "browser"] if binary else ["node", "--", "renderer/browser.mjs"]
    with tempfile.TemporaryDirectory() as folder, ThreadingHTTPServer(("127.0.0.1", 0), Site) as site, \
            ThreadingHTTPServer(("127.0.0.1", 0), Site) as trap:
        origin = f"http://127.0.0.1:{site.server_port}"
        other = f"http://127.0.0.1:{trap.server_port}"
        for server in (site, trap):
            server.remote = other
            server.rules = RULES
            server.requests = []
            server.times = []
            server.robots_status = 200
            threading.Thread(target=server.serve_forever, daemon=True).start()

        plan = Path(folder) / "capture plan.json"
        html = Path(folder) / "saved page.html"
        png = Path(folder) / "view.png"
        state = Path(folder) / "shop.json"

        def run(*pages, success=True, **options):
            plan.write_text(json.dumps(dict(pages=pages, **options)), encoding="utf-8")
            proc = subprocess.run([*command, str(plan)], cwd=ROOT, capture_output=True, timeout=20,
                                  encoding="utf-8", env=dict(os.environ, NO_PROXY="*", no_proxy="*"))
            assert (proc.returncode == 0) == success, (pages, proc.returncode, proc.stderr)
            if success:
                return json.loads(proc.stdout)["pages"]
            assert not proc.stdout.strip() and proc.stderr and "secret" not in proc.stderr, proc
            return proc.stderr

        try:
            session = dict(url=origin + "/session")
            run(session, dict(url=other), success=False)
            run(dict(url=origin, actions=[{"evaluate": "secret"}]), success=False)
            run(dict(url="file:///etc/passwd"), success=False)
            run(dict(url=origin.replace("://", "://secret@")), success=False)
            for action in [{"navigate": other + "/trap"}, {"reload": False},
                           {"select": "#secret", "values": ["a", "a"]},
                           {"select": "#secret", "values": ["a"], "value": "a"},
                           {"select": "#secret", "values": list(map(str, range(17)))},
                           {"select": "#secret", "values": ["a" * 1025]},
                           {"select": "#secret", "values": [1]},
                           {"select": "#secret"}, {"check": "input", "checked": "false"},
                           {"press": "button", "key": "Control+L"}, {"hover": "a >> b"},
                           {"wait": "h1", "text": "x", "state": "enabled"},
                           {"wait": "p", "attr": "title"}, {"wait": "h1", "timeoutMs": 0},
                           {"extract": "p", "limit": 101}, {"extract": "p", "attr": "not valid"}]:
                run(session, dict(session, actions=[action]), success=False)
            run(dict(session, includeHtml=False, htmlPath=str(html)), success=False)
            assert not site.requests

            actions = [{"load": "load"}, {"type": "#q", "text": "Blue"}, {"click": "button"},
                       {"wait": ".done"}, {"scroll": 2}, {"wait": ".scrolled", "state": "attached"},
                       {"wait": "#absent", "state": "hidden"}]
            page = dict(url=origin + "/start", actions=actions, htmlPath=str(html), screenshotPath=str(png))
            result, second = run(page, session, block=["image"], capture="text",
                                 session={"savePath": str(state)})
            assert result["url"] == origin + "/form" and result["status"] == 200, result
            assert result["blocked"] >= 7 and result["scriptErrors"] == 0, result
            assert "html" not in result and result["htmlPath"] == str(html)
            assert "Blue ink ✓" in html.read_text(encoding="utf-8")
            assert png.read_bytes().startswith(b"\x89PNG\r\n") and result["screenshotPath"] == str(png)
            assert html.stat().st_mode & 0o077 == png.stat().st_mode & 0o077 == 0
            assert "<h1>shared</h1><p>blue</p>" in second["html"], second
            assert state.stat().st_mode & 0o077 == 0
            assert "item=pen" not in json.dumps(result)
            records = {entry["type"]: entry for entry in result["network"]}
            assert "fetch" in records, result
            assert json.loads(records["fetch"]["body"]) == {"name": "ink"}
            assert records["xhr"]["body"] == "✓" and "body" not in records["script"]
            assert site.requests.count("/robots.txt") == 1
            assert set(site.requests) == {"/robots.txt", "/start", "/form", "/private/app.js",
                                          "/api", "/note", "/session", "/excluded", "/escape"}, site.requests
            assert site.times[-1] - site.times[1] >= 0.30, site.times

            dynamic = origin + "/dynamic"
            tab = origin + "/tab"
            actions = [
                {"hover": "#menu"}, {"wait": "#apply", "state": "disabled"},
                {"select": "select", "value": "blue"}, {"check": "#stock", "checked": True},
                {"wait": "#stock", "state": "checked"}, {"wait": "#apply", "state": "enabled"},
                {"press": "#apply", "key": "Enter"}, {"wait": "h1", "text": "blue", "timeoutMs": 2500},
                {"wait": "h1", "attr": "data-status", "value": "ready"},
                {"extract": "h1"}, {"extract": "li", "attr": "data-id"},
                {"extract": "li", "limit": 1}, {"extract": ".missing"},
                {"check": "#stock", "checked": False}, {"wait": "#stock", "state": "unchecked"},
                {"navigate": tab}, {"extract": "p"}, {"reload": True}, {"extract": "p"},
            ]
            read = {"extract": "#topics option:checked", "attr": "value"}
            filters = dict(url=origin + "/filters", includeHtml=False, actions=[
                {"select": "#topics", "values": ["green", "blue", "black"]}, read,
                {"select": "#topics", "values": ["black"]}, read,
                {"select": "#topics", "values": []}, read, {"extract": "output"},
            ])
            first, clean, filtered = run(dict(url=dynamic, actions=actions, includeHtml=False),
                                         dict(url=tab), filters, capture="metadata")
            assert [item["values"] for item in filtered["extractions"]] == [
                ["blue", "black", "green"], ["black"], [], ["input blue,black,green/input black/input /"],
            ], filtered
            run(dict(url=dynamic, actions=[{"hover": "#menu"},
                                          {"select": "select", "values": ["all", "blue"]}]), success=False)
            assert first["url"] == tab and "html" not in first and first["blocked"] >= 1, first
            assert [r["url"] for r in first["network"]] == [dynamic, tab, tab]
            assert first["extractions"] == [
                dict(url=dynamic, values=["Showing blue"], truncated=False),
                dict(url=dynamic, values=["1", None], truncated=False),
                dict(url=dynamic, values=["One"], truncated=True),
                dict(url=dynamic, values=[], truncated=False),
                dict(url=tab, values=["blue1"], truncated=False),
                dict(url=tab, values=["blue2"], truncated=False),
            ], first
            assert "<p>new1</p>" in clean["html"]
            assert "/mutate" not in site.requests
            run(dict(url=origin + "/large", actions=[{"extract": "p"}]), success=False)
            timeout = {"wait": "p", "text": "secret", "timeoutMs": 150}
            error = run(dict(session, actions=[timeout], htmlPath=str(html.with_suffix(".late"))), success=False)
            assert "page 1 action 1 failed (wait timeout)" in error and origin not in error, error
            assert not html.with_suffix(".late").exists()
            run(dict(session, actions=[{"navigate": origin + "/private"}]), success=False)
            run(page, success=False)  # Refuse to overwrite saved captures.
            fresh, = run(session)
            assert "<h1>new</h1><p>-</p>" in fresh["html"] and fresh["network"] == []
            saved = {"loadPath": str(state)}
            before = len(site.requests)
            run(dict(url=other), session=saved, success=False)
            run(session, session={**saved, "savePath": str(state)}, success=False)
            link = state.with_suffix(".link")
            link.symlink_to(state)
            run(session, session={"loadPath": str(link)}, success=False)
            state.chmod(0o644)
            run(session, session=saved, success=False)
            state.chmod(0o600)
            assert len(site.requests) == before
            resumed, = run(session, session=saved)
            assert "<h1>shared</h1><p>blue</p>" in resumed["html"], resumed
            for path in ("/escape", "/excluded", "/private", "/partial", "/stuck"):
                run(dict(url=origin + path), success=False, timeoutMs=3000)
            check_collections(run, site, origin, folder, binary)
            for status in (206, 503):
                before = len(site.requests)
                site.robots_status = status
                run(session, success=False)
                assert site.requests[before:] == ["/robots.txt"]
            assert "/private" not in site.requests and "/%70rivate" not in site.requests
            assert not trap.requests, trap.requests
        finally:
            site.shutdown()
            trap.shutdown()
    check_smart(native=bool(binary))
    print("Browser capture tests passed")


if __name__ == "__main__":
    main()
