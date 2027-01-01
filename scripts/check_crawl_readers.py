"""Check the live reader examples against the installed clients and loopback HTTPS."""

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pool.test import Fixture, environment, tls_server


PARAGRAPHS = ("The night ferry leaves West Pier at nine on Friday nights.",
              "Buy tickets at the café on the lower deck.")
TEXT = "\n\n".join(PARAGRAPHS)
CANONICAL = "https://publisher.example/ferry"
STORY = f"""<title>Night ferry</title>
<meta name="author" content="Sam Lee">
<meta property="article:published_time" content="2026-01-02">
<link rel="canonical" href="{CANONICAL}">
<main><div class="filter-options">Sizes</div>
<article><p>{"</p><p>".join(PARAGRAPHS)}</p></article></main>"""
EMPTY = "<nav>Menu</nav>"
# Fill four slots and hold the last one until the client returns the first row.
CHILDREN = [f"/entry/{i}" for i in range(4)]
INDEX = ('<nav><a href="/unused">Other</a><a class="entry" href="/blocked">Blocked</a>'
         + "".join(f'<a class="entry" href="{path}">Read</a>' for path in CHILDREN)
         + "</nav>")


class Readers(Fixture):
    def respond(self, site, path):
        if path == "/robots.txt":
            body = "User-agent: *\nDisallow: /blocked\n"
        elif path in ("/index", "/late"):
            body = INDEX
        elif path == CHILDREN[0]:
            body = STORY
        elif path == CHILDREN[-1]:
            # The first row must reach the caller before the last reply.
            if not site.release.wait(15):
                return self.send_error(504)
            if site.late:
                return self.send_error(503)
            body = STORY.replace("Night ferry", "Return ferry")
        elif path == "/empty" or path in CHILDREN:
            body = EMPTY
        else:
            return self.send_error(404)
        data = body.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def expected(site, reader, path, title):
    row = {"source": site.url + path}
    if reader == "articles":
        row["article"] = dict(title=title, author="Sam Lee", published="2026-01-02",
                              canonical=CANONICAL, text=TEXT, blocks=2)
    else:
        row["collection"] = dict(region="main", text=TEXT, blocks=2)
    return row


def check(work, site, binary, pool, command, reader, seed):
    site.release.clear()
    site.clients.clear()
    site.late = seed == "/late"
    args = [*command, reader, site.url + seed, pool]
    env = environment(CURL_CA_BUNDLE=site.ca, SPIDER_BIN=str(binary))
    # Leave stdout unbuffered so readline cannot keep part of the remaining
    # stream when communicate takes over. Bound the initial Cargo run too.
    with ThreadPoolExecutor(max_workers=1) as worker:
        with subprocess.Popen(args, cwd=work, env=env, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, bufsize=0) as child:
            try:
                first = worker.submit(child.stdout.readline).result(timeout=180)
                site.release.set()
                tail, errors = child.communicate(timeout=30)
            finally:
                site.release.set()
                if child.poll() is None:
                    child.kill()

    rows = [json.loads(line) for line in (first + tail).splitlines()]
    wanted = []
    paths = ["/robots.txt", seed]
    if seed != "/empty":
        paths.extend(CHILDREN)
        wanted.append(expected(site, reader, CHILDREN[0], "Night ferry"))
        if not site.late:
            wanted.append(expected(site, reader, CHILDREN[-1], "Return ferry"))
    actual = sorted(path for path, _, _ in site.clients)
    if seed == "/empty":
        status_ok = child.returncode != 0 and b"Spider crawl exited with 1" in errors
    elif site.late:
        status_ok = child.returncode != 0 and b"Spider crawl exited with 2" in errors and b"503" in errors
    else:
        status_ok = child.returncode == 0
    if not status_ok or actual != sorted(paths) or rows != wanted:
        raise ValueError(f"{command[0]} {reader} {seed} failed ({child.returncode}) "
                         f"with {rows!r}, requests {actual!r}, stderr {errors[:1000]!r}")


def examples(work, binary, pool, load_wheel):
    with tls_server(Readers) as site:
        for language, source, target, prefix, command in (
            ("python", "crawl_readers.py", "crawl_readers.py", load_wheel,
             [sys.executable, "-I", "-S", "-B", "crawl_readers.py"]),
            ("javascript", "crawl_readers.mjs", "crawl_readers.mjs", "", ["node", "crawl_readers.mjs"]),
            ("rust", "crawl_readers.rs", "src/main.rs", "", ["cargo", "run", "--quiet", "--offline", "--"]),
        ):
            example = ROOT / "bindings" / language / "examples" / source
            (work / target).write_text(prefix + example.read_text(encoding="utf8"), encoding="utf8")
            for reader in ("articles", "collections"):
                for seed in ("/index", "/late", "/empty"):
                    check(work, site, binary, pool, command, reader, seed)
            print(f"{language} streamed HTTPS articles and collections and reported late failures and empty crawls")
