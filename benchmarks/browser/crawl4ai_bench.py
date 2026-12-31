"""Optional Crawl4AI comparison using a temporary cache and sandboxed system Chromium."""

import argparse
import asyncio
import contextlib
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.metadata import version
from pathlib import Path


class Fixture(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    disable_nagle_algorithm = True

    def log_message(self, *args):
        pass

    def do_GET(self):
        # Keep the exact markup, delay and path vocabulary of run.mjs.
        match = re.fullmatch(r"/(dynamic|static)/(\d+)", self.path)
        if not match:
            return self.send_error(404)
        self.server.documents.append(self.path)
        title = "Notebook " + match[2]
        body = (f'<h1 class="ready">{title}</h1>' if match[1] == "static" else
                '<h1>Loading</h1><script>setTimeout(()=>{const h=document.querySelector("h1");h.textContent='
                + json.dumps(title) + ';h.className="ready"},50)</script>')
        data = ('<!doctype html><link rel="icon" href="data:,">' + body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def local_only(event, args):
    if event == "socket.getaddrinfo" and args[0] not in ("127.0.0.1", "localhost", "::1"):
        raise PermissionError("external lookup disabled")
    if event == "socket.connect" and isinstance(args[1], tuple) and args[1][0] not in ("127.0.0.1", "::1"):
        raise PermissionError("external connection disabled")


async def worker(origin, paths):
    if not re.fullmatch(r"http://127\.0\.0\.1:\d+", origin) or any(
        not re.fullmatch(r"/(dynamic|static)/\d+", path) for path in paths
    ):
        raise ValueError("expected local benchmark URLs")
    sys.addaudithook(local_only)
    if version("crawl4ai") != "0.9.7" or os.environ.get("CRAWL4AI_CHROMIUM_SANDBOX") != "true":
        raise RuntimeError("expected sandbox-enabled Crawl4AI 0.9.7")
    from crawl4ai import AsyncWebCrawler, BrowserConfig, CacheMode, CrawlerRunConfig
    from lxml import html

    launches = 0

    async def created(browser, **kwargs):
        nonlocal launches
        devtools = await browser.new_browser_cdp_session()
        try:
            command = await devtools.send("Browser.getBrowserCommandLine")
            if "--no-sandbox" in command["arguments"]:
                raise RuntimeError("expected Chromium sandbox")
            launches += 1
        finally:
            await devtools.detach()

    config = BrowserConfig(headless=True, verbose=False, ignore_https_errors=False, extra_args=[
        "--enable-automation", "--disable-extensions", "--disable-background-networking",
        "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
    ])
    crawler = AsyncWebCrawler(config=config)
    crawler.crawler_strategy.set_hook("on_browser_created", created)
    pages, failures = [], []
    async with crawler:
        for path in paths:
            options = CrawlerRunConfig(
                cache_mode=CacheMode.DISABLED, wait_until="domcontentloaded", wait_for="css:h1.ready",
                wait_for_timeout=5000, delay_before_return_html=0, verbose=False,
            )
            result = await crawler.arun(url=origin + path, config=options)
            if result.status_code != 200 or not result.html:
                raise RuntimeError(f"local crawl failed: {result.error_message}")
            if not result.success:
                failures.append({"path": path, "error": result.error_message})
            titles = html.fromstring(result.html).cssselect("h1.ready")
            pages.append({"url": result.url, "values": [node.text_content() for node in titles]})
    return {"launches": launches, "pages": pages, "failures": failures}


def trial(server, workload, binary_path):
    origin = f"http://127.0.0.1:{server.server_port}"
    paths = [f"/{'dynamic' if workload == 'mixed' and i % 3 == 2 else 'static'}/{i}" for i in range(6)]
    server.documents = []
    with tempfile.TemporaryDirectory() as tmp:
        binary = Path(tmp) / "browsers" / binary_path
        binary.parent.mkdir(parents=True, exist_ok=True)
        binary.symlink_to(os.environ["CHROMIUM_PATH"])
        env = dict(os.environ, HOME=tmp, CRAWL4AI_BASE_DIRECTORY=tmp, CRAWL4AI_CHROMIUM_SANDBOX="true",
                   PLAYWRIGHT_BROWSERS_PATH=str(Path(tmp) / "browsers"), NO_PROXY="*", no_proxy="*",
                   CRAWL4AI_NO_CLOUD_NOTICE="1", PYTHONDONTWRITEBYTECODE="1")
        start = time.perf_counter_ns()
        raw = subprocess.check_output([sys.executable, "-B", Path(__file__).resolve(), "--worker", origin, *paths],
                                      cwd=tmp, env=env, timeout=90)
        result = json.loads(raw)
        elapsed = round((time.perf_counter_ns() - start) / 1e6)
    expected = [{"url": origin + path, "values": [f"Notebook {i}"]} for i, path in enumerate(paths)]
    if server.documents != paths or result["pages"] != expected or result["launches"] != 1:
        raise ValueError("document requests, rendered values or browser launches differ")
    return {"engine": "crawl4ai", "elapsedMs": elapsed, "documents": len(server.documents),
            "launches": result["launches"], "browserPages": len(expected), "verified": len(expected),
            "successfulPages": len(expected) - len(result["failures"]), "failures": result["failures"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rounds", type=int, nargs="?", default=3)
    parser.add_argument("--worker", nargs="+", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        with contextlib.redirect_stdout(sys.stderr):
            result = asyncio.run(worker(args.worker[0], args.worker[1:]))
        print(json.dumps(result))
        return
    if not 1 <= args.rounds <= 20:
        parser.error("rounds must be between 1 and 20")
    browser = os.environ.setdefault("CHROMIUM_PATH", "/usr/bin/chromium")
    report = {"rounds": args.rounds, "python": sys.version.split()[0],
              "chromium": subprocess.check_output([browser, "--version"], text=True).strip(),
              "dependencies": {k: version(k) for k in ("crawl4ai", "playwright", "lxml")}, "trials": []}
    # Resolve the default channel layout outside timing. Each child gets a
    # fresh directory with a symlink to the same system browser binary.
    from playwright.sync_api import sync_playwright

    with tempfile.TemporaryDirectory() as tmp:
        os.environ["PLAYWRIGHT_BROWSERS_PATH"] = tmp
        with sync_playwright() as pw:
            binary_path = Path(pw.chromium.executable_path).relative_to(tmp)
    with ThreadingHTTPServer(("127.0.0.1", 0), Fixture) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            for workload in ("static", "mixed"):
                for index in range(args.rounds):
                    row = trial(server, workload, binary_path)
                    report["trials"].append({"workload": workload, "round": index + 1, **row})
                    print(workload, index + 1, row["elapsedMs"], "ms", file=sys.stderr)
        finally:
            server.shutdown()
            thread.join()
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
