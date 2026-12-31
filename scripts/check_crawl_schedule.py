"""Verify ordered HTTPS streaming on the installed SDKs and helper."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys
import threading

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pool.test import Fixture, environment, tls_server


class Schedule(Fixture):
    def respond(self, site, path):
        if path == "/robots.txt":
            data = b"User-agent: *\nDisallow: /skip\n"
        elif path == "/":
            data = (b'<a href="/skip">Skip</a>' +
                    b"".join(f'<a href="/{n}">Read</a>'.encode() for n in range(17)))
        elif path[1:].isdecimal() and int(path[1:]) < 17:
            n = int(path[1:])
            # Make sure the configured jobs reach the helper, and force
            # completion out of order. Do not use sleeps to infer concurrency.
            if n < 4:
                try:
                    site.wave.wait(10)
                except threading.BrokenBarrierError:
                    return self.send_error(503)
            if n == 0 and not site.second.wait(10):
                return self.send_error(503)
            if n == 16 and not site.release.wait(15):
                return self.send_error(503)
            data = f"Item {n}".encode()
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
        if path == "/1":
            site.second.set()


PYTHON = """import sys
from blood_spider import Spider

spider = Spider(https_pool=sys.argv[2])
with spider.crawl_pages(sys.argv[1], depth=1, limit=18, jobs=4, delay_ms=0,
                        retries=0, window=17, rolling=True) as pages:
    for page in pages:
        print(page.depth, page.status, page.url, flush=True)
"""

JS = """import { Spider } from "blood-spider";

const spider = new Spider({ httpsPool: process.argv[3], timeoutMs: 30000 });
for await (const page of spider.crawlPages(process.argv[2], {
  depth: 1, limit: 18, jobs: 4, delayMs: 0, retries: 0, window: 17, rolling: true
})) {
  console.log(page.depth, page.status, page.url);
}
"""

RUST = """use blood_spider::{CrawlOptions, CrawlSchedule, Spider};
use std::io::{self, Write};

fn main() -> io::Result<()> {
    let args: Vec<String> = std::env::args().collect();
    let spider = Spider::default().with_https_pool(args[2].as_str());
    let options = CrawlOptions { depth: 1, limit: 18, ..Default::default() };
    let schedule = CrawlSchedule { jobs: 4, delay_ms: 0, retries: 0,
        window: Some(17), rolling: true, ..Default::default() };
    for page in spider.crawl_pages_with_schedule(&args[1], options, schedule)? {
        let page = page?;
        println!("{} {} {}", page.depth, page.status, page.url);
        io::stdout().flush()?;
    }
    Ok(())
}
"""


def check(work, binary, pool, command):
    with tls_server(Schedule) as site:
        site.wave = threading.Barrier(4)
        env = environment(CURL_CA_BUNDLE=site.ca, SPIDER_BIN=str(binary))
        rows = [f"0 200 {site.url}/"] + [f"1 200 {site.url}/{i}" for i in range(17)]

        def consume(stream):
            prefix = [stream.readline().rstrip("\n") for _ in range(2)]
            if prefix == rows[:2]:
                site.release.set()
            return prefix + stream.read().splitlines()

        with ThreadPoolExecutor(max_workers=1) as reader:
            with subprocess.Popen([*command, site.url + "/", pool], cwd=work, env=env,
                                  text=True, stdout=subprocess.PIPE) as child:
                output = reader.submit(consume, child.stdout)
                try:
                    status = child.wait(timeout=180)
                finally:
                    site.release.set()
                    if child.poll() is None:
                        child.kill()
                actual = output.result(timeout=10)
        paths = sorted(path for path, _, _ in site.clients)
        wanted = sorted(["/robots.txt", "/"] + [f"/{i}" for i in range(17)])
        if status or actual != rows or paths != wanted:
            raise ValueError(f"{command[0]} failed the rolling HTTPS example ({status}, {len(actual)} pages)")


def examples(work, binary, pool, load_wheel):
    for filename, example, command in (
        ("rolling.py", load_wheel + PYTHON, [sys.executable, "-I", "-S", "-B", "rolling.py"]),
        ("rolling.mjs", JS, ["node", "rolling.mjs"]),
        ("src/main.rs", RUST, ["cargo", "run", "--quiet", "--offline", "--"]),
    ):
        (work / filename).write_text(example, encoding="utf8")
        check(work, binary, pool, command)
        print(f"{filename} returned 18 ordered HTTPS pages and streamed before the last reply")
