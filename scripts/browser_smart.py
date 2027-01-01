"""Loopback tests for selective rendering, isolated leases and opt-in resources."""

import json
import os
import subprocess
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV = dict(os.environ, NO_PROXY="*", no_proxy="*")


class Fixture(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.server.log.append((self.path, self.headers.get("Cookie"), self.headers.get("Authorization")))
        path = self.path.split("?")[0]
        remote = self.server.remote

        def send(body="", mime="text/html", status=200, **headers):
            self.send_response(status)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            for name, value in headers.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body.encode())

        if path == "/robots.txt":
            return send("User-agent: *\nDisallow: /private", "text/plain")
        if path == "/browser-stock.json":
            return send((ROOT / "examples/browser-stock.json").read_text(encoding="utf8"), "application/json")
        if path in ("/original.html", "/live.html", "/browser-api.html"):
            return send((ROOT / "examples" / path[1:]).read_text(encoding="utf8"))
        if path == "/moved":
            return send(status=302, Location="/original.html")
        if path == "/escape":
            return send(status=302, Location=remote + "/trap")
        if path == "/bounce.js":
            return send(status=302, Location="/private.js")
        if path == "/concurrent":
            try:
                self.server.barrier.wait(timeout=15)
            except threading.BrokenBarrierError:
                return send(status=503)
            return send("<h1>Ready</h1>")
        if path == "/error":
            return send(status=403)
        if path == "/partial":
            return send(status=206)
        if path == "/sign-in":
            return send("<script>localStorage.color='blue'</script>", **{"Set-Cookie": "auth=secret; HttpOnly; Path=/"})
        if path == "/profile":
            signed = self.headers.get("Cookie") == "auth=secret"
            return send(f"""<h1>{'Member' if signed else 'Guest'}</h1><p></p>
              <script>document.querySelector("p").textContent = localStorage.color || "-"</script>""")
        if path == "/assets":
            return send("""<h1>Base</h1>
              <script src="REMOTE/allowed.js"></script>
              <script src="REMOTE/private.js"></script>
              <script src="REMOTE/bounce.js"></script>
              <script>fetch('REMOTE/trap').catch(()=>{})</script>
              <iframe id="local" src="/child"></iframe>
              <iframe src="REMOTE/trap"></iframe>""".replace("REMOTE", remote))
        if path == "/allowed.js":
            return send("document.querySelector('h1').textContent='Enhanced'", "text/javascript",
                        **{"Set-Cookie": "auth=wrong; Path=/"})
        if path == "/child":
            return send("""<button onclick="this.textContent='Read'">Open</button><p>One</p><p>Two</p>""")
        if path == "/sequence":
            return send("""<h1>Loading</h1><script>
              (async () => {
                for (const path of ['/price?next', '/items', '/price?last']) await fetch(path);
                document.querySelector('h1').textContent = 'Done';
              })();
              </script>""")
        if path == "/retry":
            # Initial data arrives while the click is waiting for the button
            # to become enabled. Only the retry supplies the new value.
            return send("""<button disabled>Refresh</button><script>
              const button = document.querySelector('button');
              setTimeout(async () => {
                await fetch('/quote?initial');
                button.disabled = false;
              }, 600);
              button.onclick = async () => {
                const response = await fetch('/quote?failed');
                if (!response.ok) setTimeout(() => fetch('/quote?retry'), 300);
              };
              </script>""")
        if path == "/quote":
            if self.path.endswith("?failed"):
                return send('{"ready":true,"price":0}', "application/json", status=503)
            price = 20 if self.path.endswith("?initial") else 22
            return send(json.dumps({"ready": True, "price": price}), "application/json")
        if path == "/redirect-refresh":
            # A click releases an older fetch. Both redirect hops and the
            # final JSON arrive after the click, with no fresh price request.
            return send("""<button>Release</button><script>
              const earlier = fetch('/pending-quote').then(r => r.json());
              fetch('/gate');
              document.querySelector('button').onclick = async function () {
                await fetch('/release');
                await earlier;
                this.textContent = 'Done';
              };
              </script>""")
        if path == "/pending-quote":
            self.server.pending.set()
            if not self.server.release.wait(5):
                return send(status=503)
            return send(status=302, Location="/quote-hop")
        if path == "/quote-hop":
            return send(status=307, Location="/price?secret")
        if path == "/refresh":
            # The first matching request is still pending at click time.
            # The fresh XHR follows a redirect and must satisfy the wait.
            return send("""<button>Refresh</button><script>
              const earlier = fetch('/price?old').then(r => r.json());
              fetch('/gate');
              document.querySelector('button').onclick = async () => {
                await fetch('/release');
                await earlier;
                setTimeout(() => {
                  const xhr = new XMLHttpRequest();
                  xhr.open('GET', '/quote-hop');
                  xhr.send();
                }, 300);
              };
              </script>""")
        if path == "/gate":
            if not self.server.pending.wait(5):
                return send(status=503)
            return send('{}', "application/json")
        if path == "/release":
            self.server.release.set()
            return send()
        if path == "/price":
            if self.path.endswith("?old"):
                self.server.pending.set()
                if not self.server.release.wait(5):
                    return send(status=503)
                return send('{"ready":true,"price":10}', "application/json")
            return send('{"ready":true,"price":12}', "application/json")
        if path == "/identifiers":
            return send("""<h1>Pending</h1><script>
              (async () => {
                for (const path of ['/large-id', '/negative-id', '/string-id']) await fetch(path);
                document.querySelector('h1').textContent = 'Done';
              })();
              </script>""")
        if path == "/large-id":
            return send('{"id":9007199254740993,"price":12.5}', "application/json")
        if path == "/negative-id":
            return send('[{"id":7},{"id":-9007199254740993}]', "application/json")
        if path == "/string-id":
            return send('[{"id":"9007199254740993"},{"id":-9007199254740991},{"id":9007199254740991}]',
                        "application/json")
        if path == "/apis":
            return send("""<h1>Pending</h1><script>
              Promise.all(['/items?token=secret','/nested','/bad','/huge','/ignore','/error','/plain']
                .map(path=>fetch(path).then(response=>response.text())))
                .then(()=>document.querySelector("h1").textContent='Done');
              </script>""")
        if path == "/items":
            return send('[{"id":7,"password":"secret"},{"id":9,"note":true}]', "application/json")
        if path == "/nested":
            return send('{"id":{"password":"secret"}}', "application/json")
        if path == "/huge":
            return send('{"id":"' + 'x' * 524288 + '"}', "application/json")
        if path == "/plain":
            return send("secret", "text/plain")
        if path == "/bad":
            return send("secret", "application/json")
        if path == "/ignore":
            return send('{"id":"secret"}', "application/json")
        return send(status=400)


def check_api_waits(run, site, saved, native):
    example = json.loads((ROOT / "examples/browser-api.json").read_text(encoding="utf8"))
    page = example.pop("pages")[0]
    page["url"] = site.origin + "/browser-api.html"
    wait = page["actions"][-1]
    before = len(site.log)
    for invalid in (dict(wait, waitApi="/other"), dict(wait, waitApi=site.origin + wait["waitApi"]),
                    dict(wait, field="warehouse"), dict(wait, equals=None), dict(wait, equals=[]),
                    dict(wait, equals="x" * 1025), dict(wait, timeoutMs=0), dict(wait, timeoutMs=30001),
                    dict(wait, click="button"), {"waitApi": wait["waitApi"], "equals": False},
                    {"waitApi": wait["waitApi"], "field": "sku"}):
        run([dict(page, actions=[invalid])], success=False, **example)
    run([page], success=False)
    assert len(site.log) == before

    # The application publishes no completion marker in the DOM.
    result = run([page], cli=native, **example)["pages"][0]
    assert result["network"] == [{
        "url": site.origin + "/browser-stock.json", "type": "fetch", "status": 200, "method": "GET",
        "json": [{"sku": "paper", "available": False}, {"sku": "ink", "available": True}],
    }], result

    # Scan each path independently, including requests completed before
    # the first wait. The second price wait needs a distinct response.
    sequence = {"url": site.origin + "/sequence", "includeHtml": False, "actions": [
        {"wait": "h1", "text": "Done"},
        {"waitApi": "/price", "timeoutMs": 500}, {"waitApi": "/price", "timeoutMs": 500},
        {"waitApi": "/items", "field": "id", "equals": 9, "timeoutMs": 500},
    ]}
    result = run([sequence], capture="api", api=[
        {"path": "/price", "fields": ["price"]}, {"path": "/items", "fields": ["id"]},
    ])
    assert [item["url"] for item in result["pages"][0]["network"]] == [
        site.origin + path for path in ("/price", "/items", "/price")
    ]
    retry = {"url": site.origin + "/retry", "includeHtml": False, "actions": [
        {"click": "button"},
        {"waitApi": "/quote", "field": "ready", "equals": True, "timeoutMs": 3000},
    ]}
    quotes = [{"path": "/quote", "fields": ["ready", "price"]}]
    result = run([retry], capture="api", api=quotes, cli=native)
    records = result["pages"][0]["network"]
    assert [r["status"] for r in records] == [200, 503, 200], result
    assert records[0]["json"]["price"] == 20 and records[1]["omitted"] == "status"
    assert records[2]["json"]["price"] == 22
    assert [path for path, *_ in site.log if path.startswith("/quote")] == [
        "/quote?initial", "/quote?failed", "/quote?retry"
    ]

    site.pending = threading.Event()
    site.release = threading.Event()
    refresh = {"url": site.origin + "/refresh", "includeHtml": False, "actions": [
        {"waitApi": "/gate", "timeoutMs": 3000}, {"click": "button"},
        {"waitApi": "/price", "field": "ready", "equals": True, "timeoutMs": 3000},
    ]}
    result = run([refresh], capture="api", api=[
        {"path": "/price", "fields": ["price", "ready"]}, {"path": "/gate", "fields": ["id"]},
    ])
    prices = [r for r in result["pages"][0]["network"] if r["url"].endswith("/price")]
    assert [(r["type"], r["json"]["price"]) for r in prices] == [("fetch", 10), ("xhr", 12)], result
    assert "secret" not in json.dumps(result)

    # A redirect continues the original fetch. The completed projection
    # stays available for capture, but belongs to the pre-click request.
    site.pending = threading.Event()
    site.release = threading.Event()
    redirected = {"url": site.origin + "/redirect-refresh", "htmlPath": str(saved), "actions": [
        {"waitApi": "/gate", "timeoutMs": 3000}, {"click": "button"},
        {"wait": "button", "text": "Done"},
        {"waitApi": "/price", "timeoutMs": 300},
    ]}
    before = len(site.log)
    error = run([redirected], capture="api", api=[
        {"path": "/price", "fields": ["price"]}, {"path": "/gate", "fields": ["id"]},
    ], success=False)
    assert "page 1 action 4 failed (waitApi timeout)" in error and not saved.exists(), error
    paths = [path for path, *_ in site.log[before:] if path in ("/release", "/quote-hop", "/price?secret")]
    assert paths == ["/release", "/quote-hop", "/price?secret"], paths

    # A failed action before waitApi stops the plan immediately. Neither
    # a previous page's projection nor its pending output can survive it.
    before = len(site.log)
    earlier = dict(page, includeHtml=True, htmlPath=str(saved))
    failed = dict(page, actions=[{"wait": "#secret", "timeoutMs": 150}, *page["actions"]])
    error = run([earlier, failed], success=False, **example)
    assert "page 2 action 1 failed (wait timeout)" in error and not saved.exists(), error
    assert [path for path, *_ in site.log[before:] if path.startswith("/browser-stock")] == [
        "/browser-stock.json?source=refresh"
    ]

    # Neighboring 64-bit numeric IDs must not collapse into a false match.
    # Invalid waits are rejected before robots or page navigation.
    ids = [{"path": path, "fields": ["id"]} for path in ("/large-id", "/negative-id", "/string-id")]
    ready = {"wait": "h1", "text": "Done"}
    page = {"url": site.origin + "/identifiers", "includeHtml": False}
    before = len(site.log)
    for value in (2**53, -(2**53), 2**53 + 1):
        match = {"waitApi": "/large-id", "field": "id", "equals": value, "timeoutMs": 300}
        run([dict(page, actions=[ready, match])], capture="api", api=ids, success=False)
    assert len(site.log) == before
    match = {"waitApi": "/string-id", "field": "id", "equals": "9007199254740993", "timeoutMs": 500}
    result = run([dict(page, actions=[ready, match])], capture="api", api=ids, cli=native)
    first, second, third = result["pages"][0]["network"]
    assert first["omitted"] == second["omitted"] == "invalid"
    assert "json" not in first and "json" not in second
    assert third["json"] == [{"id": "9007199254740993"}, {"id": -(2**53 - 1)}, {"id": 2**53 - 1}]
    # Ignore unselected numeric IDs and keep ordinary decimal values.
    price = {"waitApi": "/large-id", "field": "price", "equals": 12.5, "timeoutMs": 500}
    result = run([dict(page, actions=[ready, price])], capture="api",
                 api=[{"path": "/large-id", "fields": ["price"]}])
    assert result["pages"][0]["network"][0]["json"] == {"price": 12.5}

    # Omitted projections, repeated waits and values with the wrong type
    # cannot resolve a wait, even when the response arrived before the wait.
    api = [{"path": path, "fields": ["id"]} for path in ("/items", "/bad")]
    complete = {"wait": "h1", "text": "Done"}
    item = {"waitApi": "/items", "field": "id", "equals": 9, "timeoutMs": 300}
    for actions in ([item, item], [dict(item, equals="9")], [{"waitApi": "/bad", "timeoutMs": 300}]):
        run([{"url": site.origin + "/apis", "actions": [complete, *actions], "htmlPath": str(saved)}],
            capture="api", api=api, success=False)
        assert not saved.exists()


def browser_env(binary):
    env = ENV.copy()
    if binary is not None:
        # The renderer invokes Spider separately for CSS validation.
        env["SPIDER_BIN"] = binary
    return env


def run_browser(plan, binary, *, cli, chromium=True, timeout=35):
    env = browser_env(binary)
    if not chromium:
        env["CHROMIUM_PATH"] = "/missing"
    command = [binary, "browser"] if cli else ["node", "--", "renderer/browser.mjs"]
    return subprocess.run([*command, str(plan)], cwd=ROOT, capture_output=True,
                          timeout=timeout, encoding="utf8", env=env, check=False)


def check_plans(folder, site, assets, binary):
    origin = site.origin
    other = assets.origin
    plan = Path(folder) / "plan.json"
    snapshot = Path(folder) / "private.json"
    saved = Path(folder) / "page.html"

    def run(pages, success=True, chromium=True, cli=False, **options):
        plan.write_text(json.dumps(dict(pages=pages, **options)), encoding="utf8")
        proc = run_browser(plan, binary, cli=cli, chromium=chromium)
        assert (proc.returncode == 0) == success, (pages, proc.returncode, proc.stderr)
        if success:
            return json.loads(proc.stdout)
        assert not proc.stdout and proc.stderr and "secret" not in proc.stderr, proc
        return proc.stderr

    profile = {"url": origin + "/profile", "includeHtml": False, "actions": [{"extract": "h1"}, {"extract": "p"}]}
    for options in ({"frames": "yes"}, {"resourceOrigins": [other + "/trap"]},
                    {"resourceOrigins": [origin]}, {"resourceOrigins": ["http://secret@localhost"]},
                    {"strategy": "auto"}, {"rules": [{"pathPrefix": "//trap", "strategy": "browser"}]},
                    {"capture": "api"}, {"api": []}, {"session": {"require": {"wait": "h1"}}},
                    {"capture": "api", "api": [{"path": "/items", "fields": ["constructor"]}]}):
        run([profile], success=False, **options)
    run([dict(profile, actions=[{"extract": "h1", "frame": "#child"}])], success=False)
    assert not site.log and not assets.log

    if binary is not None:
        example = json.loads((ROOT / "examples/browser-auto.json").read_text(encoding="utf8"))
        pages = example["pages"]
        for page in pages:
            page["url"] = page["url"].replace("http://127.0.0.1:8765", origin)
        static, live = pages
        report = run([dict(static, url=origin + "/moved")], strategy="auto", chromium=False)
        assert report["metrics"]["launches"] == 0 and report["metrics"]["requests"] == 2, report
        assert report["pages"][0]["url"] == static["url"]
        assert report["pages"][0]["validation"]["values"] == ["Field Notes"]
        report = run(pages, strategy="auto", cli=True)
        metrics = report["metrics"]
        assert metrics["httpPages"] == metrics["browserPages"] == metrics["launches"] == metrics["fallbacks"] == 1
        assert metrics["requests"] == 3 and metrics["robotsChecks"] == 1 and metrics["bytes"] > 0
        assert metrics["elapsedMs"] > 0 and report["pages"][1]["metrics"]["fallback"] == "validation"
        assert report["pages"][1]["validation"] == {"matched": 1, "valid": True, "values": ["In stock"]}
        assert all("html" not in page for page in report["pages"])
        run([static, dict(live, actions=live["fallbackActions"])], strategy="auto", success=False)
        browser = dict(live, actions=live["fallbackActions"])
        del browser["fallbackActions"]
        report = run([static, browser], strategy="auto", rules=[{"pathPrefix": "/live", "strategy": "browser"}])
        assert report["metrics"]["fallbacks"] == 0 and report["metrics"]["requests"] == 2
        for path in ("/private", "/error", "/partial", "/escape"):
            before = len(site.log)
            run([dict(static, url=origin + path)], strategy="auto", success=False)
            assert len(site.log) - before == (1 if path == "/private" else 2)
        assert not assets.log
        invalid = dict(static, validate={"css": "h1", "minCount": 2})
        run([invalid], strategy="http", success=False)
        run([dict(static, includeHtml=True, htmlPath=str(saved)), invalid], strategy="auto", success=False)
        assert not saved.exists()
        run([static], strategy="auto", session={"savePath": str(snapshot)}, success=False)
        assert not snapshot.exists()

    run([{"url": origin + "/sign-in"}], session={"savePath": str(snapshot)})
    private = {"loadPath": str(snapshot), "require": {"wait": "h1", "text": "Member", "timeoutMs": 500}}
    result = run([profile], session=private)["pages"][0]
    assert [entry["values"] for entry in result["extractions"]] == [["Member"], ["blue"]], result
    run([profile], session=dict(private, require={"wait": "#expired", "timeoutMs": 150},
                                savePath=str(saved)), success=False)
    assert not saved.exists()
    base = {"url": origin + "/assets", "actions": [{"load": "load"}, {"extract": "h1"}]}
    plain = run([base])["pages"][0]
    assert plain["extractions"][0]["values"] == ["Base"] and not assets.log
    assert "/child" not in [path for path, *_ in site.log]
    frame = dict(base, actions=base["actions"] + [
        {"frame": "#local", "click": "button"},
        {"frame": "#local", "wait": "button", "text": "Read"},
        {"frame": "#local", "extract": "button"},
        {"frame": "#local", "collect": "p", "scroll": True, "limit": 2},
    ])
    enhanced = run([frame, profile], frames=True, resourceOrigins=[other],
                   session={"loadPath": str(snapshot)}, metrics=True)
    first, second = enhanced["pages"]
    assert enhanced["metrics"]["robotsChecks"] == 2
    assert [entry["values"] for entry in first["extractions"]] == [["Enhanced"], ["Read"]], first
    assert first["extractions"][1]["url"] == origin + "/child"
    assert first["collections"][0]["values"] == ["One", "Two"]
    assert second["extractions"][0]["values"] == ["Member"]
    assert sorted(assets.log) == [(path, None, None) for path in ("/allowed.js", "/bounce.js", "/robots.txt")], assets.log

    api = [{"path": "/" + name, "fields": ["id", "note"]} for name in ("items", "bad", "nested", "huge", "error", "plain")]
    requests = {"url": origin + "/apis", "includeHtml": False, "actions": [
        {"wait": "h1", "text": "Done"}, {"waitApi": "/items", "field": "id", "equals": 9, "timeoutMs": 300},
    ]}
    result = run([requests], capture="api", api=api)
    assert "secret" not in json.dumps(result)
    records = {entry["url"].split("/")[-1]: entry for entry in result["pages"][0]["network"]}
    assert records.pop("items")["json"] == [{"id": 7, "note": None}, {"id": 9, "note": True}]
    assert {name: item["omitted"] for name, item in records.items()} == {
        "nested": "invalid", "bad": "invalid", "huge": "limit", "error": "status", "plain": "type"}

    check_api_waits(run, site, saved, native=binary is not None)
    plans = [
        {"pages": [{"url": origin + "/sign-in"}]},
        {"pages": [profile]},
        {"pages": [{"url": other + "/trap"}]},
        {"pages": [profile], "session": {"loadPath": str(snapshot)}},
        {"pages": [dict(profile, htmlPath=str(saved), includeHtml=True)]},
        {"pages": [dict(profile, actions=[{"wait": "#secret", "timeoutMs": 150}])]},
        {"pages": [profile]},
    ]
    proc = subprocess.run(["node", "renderer/browser-pool.mjs", "--browser-origin", origin, "--workers", "2"],
                          input="".join(json.dumps(p) + "\n" for p in plans), cwd=ROOT, capture_output=True,
                          encoding="utf8", timeout=40, env=browser_env(binary), check=True)
    rows = sorted((json.loads(line) for line in proc.stdout.splitlines()), key=lambda row: row["id"])
    assert [row["ok"] for row in rows] == [True, True, False, False, False, False, True], rows
    assert "secret" not in proc.stdout + proc.stderr and not saved.exists()
    assert rows[0]["metrics"]["launches"] == 1 and rows[1]["metrics"]["reused"]
    assert rows[-1]["metrics"]["launches"] == 1
    assert [entry["values"] for entry in rows[1]["pages"][0]["extractions"]] == [["Guest"], ["-"]]

    # Both sites must see a navigation before either can answer. This also
    # checks that responses remain attributable when jobs finish out of order.
    site.barrier = assets.barrier = threading.Barrier(2)
    command = ["node", "renderer/browser-pool.mjs", "--workers", "2",
               "--browser-origin", origin, "--browser-origin", other]
    plans = [{"pages": [{"url": host + "/concurrent", "actions": [{"extract": "h1"}]}]}
             for host in (origin, other)]
    proc = subprocess.run(command, cwd=ROOT, env=browser_env(binary), capture_output=True, timeout=40, encoding="utf8", check=True,
                          input="".join(json.dumps(p) + "\n" for p in plans))
    rows = sorted((json.loads(line) for line in proc.stdout.splitlines()), key=lambda row: row["id"])
    assert [row["id"] for row in rows] == [1, 2]
    for row, item in zip(rows, plans, strict=True):
        assert row["ok"] and row["metrics"]["launches"] == 1
        assert row["pages"][0]["url"] == item["pages"][0]["url"]
        assert row["pages"][0]["extractions"][0]["values"] == ["Ready"]
    for invalid in ("{}", "x" * (256 * 1024 + 1) + "\n"):
        proc = subprocess.run(command, cwd=ROOT, env=browser_env(binary), capture_output=True, timeout=10, encoding="utf8",
                              input=invalid, check=False)
        assert proc.returncode and not proc.stdout and proc.stderr


def check_smart(binary):
    with tempfile.TemporaryDirectory() as folder, ThreadingHTTPServer(("127.0.0.1", 0), Fixture) as site, \
            ThreadingHTTPServer(("127.0.0.1", 0), Fixture) as assets:
        for server in (site, assets):
            server.origin = f"http://127.0.0.1:{server.server_port}"
            server.log = []
        for server in (site, assets):
            server.remote = assets.origin
            threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            check_plans(folder, site, assets, binary)
        finally:
            site.shutdown()
            assets.shutdown()
    print("Selective browsing, pooled contexts, private state, frames, assets and API checks passed")


if __name__ == "__main__":
    check_smart(str(ROOT / "spider"))
