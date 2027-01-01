"""Exercise session and live crawl examples from a clean directory with release packages."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, HTTPServer
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from threading import Event
from zipfile import ZipFile

from package import VERSION

ROOT = Path(__file__).resolve().parents[1]


def blocks():
    guide = (ROOT / "docs/integrations.md").read_text(encoding="utf8")
    guide = guide.split("## Check typed rows against a saved page\n")[1]
    first, rest = guide.split("### Reuse a worker across batches")
    sessions = rest.split("### Use several approved layouts")[0]

    def snippet(text, language):
        pattern = rf"```{language}\n(.*?)\n```"
        (code,) = re.findall(pattern, text, flags=re.DOTALL)
        return code

    python = snippet(first, "python").split("for page in Spider")[0]
    js = snippet(first, "js").split("const results =")[0]
    rust = snippet(first, "rust").split("    let rule =")[0]
    return (
        python + snippet(sessions, "python"),
        js.replace("./bindings/javascript/index.js", "blood-spider") + snippet(sessions, "js"),
        rust + snippet(sessions, "rust") + "\n    Ok(())\n}\n",
    )


def client_example(language, fence, heading):
    guide = (ROOT / "bindings" / language / "README.md").read_text(encoding="utf8")
    section = guide.split(f"## {heading}\n")[1].split("\n## ")[0]
    (snippet,) = re.findall(rf"```{fence}\n(.*?)\n```", section, flags=re.DOTALL)
    return snippet


PROSE_PYTHON = """from pathlib import Path
from blood_spider import Spider

story = Path("story.html").read_text(encoding="utf8")
large = Path("large.html").read_text(encoding="utf8")
spider = Spider()
with spider.prose_session() as reader:
    for page in reader.prose_many([large, "", story]):
        if page.ok:
            print("ok", page.value)
        elif page.error:
            print("rejected", page.error)
        else:
            print("empty", len(page.value))
    print(reader.prose(story.replace("east", "west")))

with spider.prose_session(markdown=True, large_file=True) as reader:
    print(reader.prose(large), end="")
"""

PROSE_JS = """import { readFileSync } from "node:fs";
import { Spider } from "blood-spider";

const story = readFileSync("story.html", "utf8");
const large = readFileSync("large.html", "utf8");
const spider = new Spider();
const reader = spider.proseSession();
try {
  for (const page of await reader.proseMany([large, "", story])) {
    if (page.ok) console.log("ok", page.value);
    else if (page.error) console.log("rejected", page.error);
    else console.log("empty", page.value.length);
  }
  console.log(await reader.prose(story.replace("east", "west")));
} finally {
  await reader.close();
}

const markdown = spider.proseSession({ markdown: true, largeFile: true });
try {
  process.stdout.write(await markdown.prose(large));
} finally {
  await markdown.close();
}
"""

PROSE_RUST = """use blood_spider::{Page, Spider};
use std::fs::read_to_string;

fn main() -> std::io::Result<()> {
    let story = read_to_string("story.html")?;
    let large = read_to_string("large.html")?;
    let spider = Spider::default();
    let mut reader = spider.prose_session()?;
    for page in reader.prose_many(&[&large, "", &story])? {
        match page {
            Page::Ok(text) => println!("ok {text}"),
            Page::Error(reason) => println!("rejected {reason}"),
            Page::Empty(text) => println!("empty {}", text.len()),
        }
    }
    println!("{}", reader.prose(&story.replace("east", "west"))?);
    reader.close()?;

    let mut markdown = spider.large_file().prose_markdown_session()?;
    print!("{}", markdown.prose(&large)?);
    markdown.close()
}
"""


def check_prose(work, load_wheel, run):
    """Check per-page outcomes, reuse after rejection, and prose Markdown on large pages."""
    story = (
        "<article><h1>Crossing times</h1><div itemprop='articleBody'>"
        "<p>The ferry leaves the <strong>east pier</strong> every half hour.</p>"
        "<h2>Last crossing</h2><p>Check the timetable before you leave.</p></div></article>"
    )
    # The comment pushes decoded HTML over 2 MiB and keeps the JSON frame under 4 MiB.
    large = "<!--" + "x" * (2 * 1024**2) + "-->" + story.replace("east", "north")
    (work / "story.html").write_text(story, encoding="utf8")
    (work / "large.html").write_text(large, encoding="utf8")
    expected = (
        "rejected limit\nempty 0\n"
        "ok The ferry leaves the east pier every half hour.\nLast crossing\nCheck the timetable before you leave.\n"
        "The ferry leaves the west pier every half hour.\nLast crossing\nCheck the timetable before you leave.\n"
        "The ferry leaves the **north pier** every half hour.\n\n"
        "## Last crossing\n\nCheck the timetable before you leave.\n"
    )
    for filename, source, command in (
        ("prose.py", load_wheel + PROSE_PYTHON, [sys.executable, "-I", "-S", "-B", "prose.py"]),
        ("prose.mjs", PROSE_JS, ["node", "prose.mjs"]),
        ("src/main.rs", PROSE_RUST, ["cargo", "run", "--quiet", "--offline"]),
    ):
        (work / filename).write_text(source, encoding="utf8")
        output = run(*command)
        if output != expected:
            raise ValueError(f"{filename} returned unexpected prose or Markdown: {output[:500]!r}")


def check_crawl(work, env, source, filename, command, *, gate_timeout=10):
    """Withhold the product until the example prints the seed to its pipe."""
    example = "https://example.org/catalog/"
    if re.findall(r"""https?://[^"']*""", source, flags=re.I) != [example]:
        raise ValueError(f"{filename} must have exactly one example catalog URL")

    # ASCII keeps lengths identical in code points, UTF-16 units and UTF-8 bytes.
    catalog = b"""<a class="product" href="item#top">Item</a>
<a class="product" href="item">Duplicate</a>
<a class="product" href="/blocked">Blocked</a>
<a href="/other">Other</a>"""
    product = b'<h1>Ferry</h1><a class="product" href="/nested">Nested</a>'
    pages = {
        "/robots.txt": b"User-agent: *\nDisallow: /blocked\n",
        "/catalog/": catalog,
        "/catalog/item": product,
    }
    requests = []
    printed = Event()
    timed_out = False

    class Catalog(BaseHTTPRequestHandler):
        timeout = 10

        def log_message(self, *args):
            pass

        def do_GET(self):
            nonlocal timed_out
            requests.append(self.path)
            if self.path not in pages:
                return self.send_error(404)
            if self.path == "/catalog/item" and not printed.wait(gate_timeout):
                timed_out = True
                return self.send_error(503)
            body = pages[self.path]
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    with HTTPServer(("127.0.0.1", 0), Catalog) as server:
        url = f"http://127.0.0.1:{server.server_port}/catalog/"
        (work / filename).write_text(source.replace(example, url), encoding="utf8")
        expected = [f"0 200 {url} {len(catalog)}", f"1 200 {url}item {len(product)}"]

        def read_pages(pipe):
            first = pipe.readline()
            if first == expected[0] + "\n":
                printed.set()
            return (first + pipe.read()).splitlines()

        local_env = {**env, "NO_PROXY": "127.0.0.1", "no_proxy": "127.0.0.1"}
        with ThreadPoolExecutor(max_workers=2) as workers:
            serving = workers.submit(server.serve_forever, 0.05)
            try:
                with subprocess.Popen(command, cwd=work, env=local_env, stdout=subprocess.PIPE,
                                      text=True) as child:
                    output = workers.submit(read_pages, child.stdout)
                    try:
                        code = child.wait(timeout=300)
                        lines = output.result()
                    finally:
                        if child.poll() is None:
                            child.kill()
            finally:
                printed.set()
                server.shutdown()
                serving.result()

    if timed_out:
        raise ValueError(f"{filename} did not stream the seed before the product response")
    if code:
        raise subprocess.CalledProcessError(code, command)
    if requests != list(pages) or lines != expected:
        raise ValueError(f"{filename} unexpected crawl requests {requests!r} or pages {lines!r}")


def check_focus(work, load_wheel, run, binary):
    """Compare the three published client examples with the matching native readers."""
    main, focus = [run(binary, "markdown", "examples/harbor-guide.html", mode)
                   for mode in ("--main", "--focus")]
    if "More trips" not in main or "More trips" in focus or "| Fish market | West Pier |" not in focus:
        raise ValueError("mixed-page fixture no longer distinguishes the readers")
    expected = f"{main}\n{focus}\nEmpty Markdown\n"
    for language, fence, filename, prefix, command in (
        ("python", "python", "focus.py", load_wheel, [sys.executable, "-I", "-S", "-B", "focus.py"]),
        ("javascript", "js", "focus.mjs", "", ["node", "focus.mjs"]),
        ("rust", "rust", "src/main.rs", "", ["cargo", "run", "--quiet", "--offline"]),
    ):
        snippet = client_example(language, fence, "Read a mixed layout")
        (work / filename).write_text(prefix + snippet, encoding="utf8")
        if run(*command) != expected:
            raise ValueError(f"{language} mixed-page example differs from the main or focus reader")


def exercise(directory, binary, work, pool=None):
    base = f"blood-spider-{VERSION}"
    env = {**os.environ, "SPIDER_BIN": str(binary)}

    def run(*command):
        return subprocess.run(
            command, cwd=work, env=env, check=True, text=True, stdout=subprocess.PIPE, timeout=300
        ).stdout

    examples = work / "examples"
    examples.mkdir()
    for name in ("original.html", "moved.html", "changed.html", "product.json", "harbor-guide.html"):
        shutil.copyfile(ROOT / "examples" / name, examples / name)
    run(binary, "record", "examples/original.html", "--schema", "examples/product.json",
        "--output", "product-snapshot.json")
    py, js, rust = blocks()

    # Load only files from the published packages. Ignore the developer's
    # site-packages, source directory and Python path.
    wheel = directory / f"blood_spider-{VERSION}-py3-none-any.whl"
    with ZipFile(wheel) as archive:
        archive.getinfo("blood_spider/py.typed")
    load_wheel = f"import sys\nsys.path.insert(0, {str(wheel)!r})\n"
    (work / "example.py").write_text(load_wheel + py, encoding="utf8")
    python_out = run(sys.executable, "-I", "-S", "-B", "example.py")
    guide = (ROOT / "docs/integrations.md").read_text(encoding="utf8")
    section = guide.split("## Handle a rejected page\n", 1)[1].split("\n## ", 1)[0]
    (rejected,) = re.findall(r"```python\n(.*?)\n```", section, flags=re.DOTALL)
    (work / "rejected.py").write_text(load_wheel + rejected, encoding="utf8")
    guidance = run(sys.executable, "-I", "-S", "-B", "rejected.py")
    if guidance != "Provide a full base URL, such as https://example.org/news/\n":
        raise ValueError("the installed Python client did not expose the page rejection")

    with tarfile.open(directory / f"{base}.tgz", "r:gz") as archive:
        archive.extractall(work / "node_modules", filter="data")
    (work / "node_modules/package").rename(work / "node_modules/blood-spider")
    (work / "example.mjs").write_text(js, encoding="utf8")
    node_out = run("node", "example.mjs")

    with tarfile.open(directory / f"{base}.crate", "r:gz") as archive:
        archive.extractall(work, filter="data")
    crate = work / base
    (work / "src").mkdir()
    (work / "src/main.rs").write_text(rust, encoding="utf8")
    (work / "Cargo.toml").write_text(
        '[package]\nname="guide"\nversion="0.1.0"\nedition="2021"\n'
        f'[dependencies]\nblood-spider = {{ path = "{base}" }}\nserde_json = "1"\n', encoding="utf8"
    )
    shutil.copyfile(crate / "Cargo.lock", work / "Cargo.lock")
    rust_out = run("cargo", "run", "--quiet", "--offline")
    check_focus(work, load_wheel, run, binary)

    for subject in ("Markdown", "JSON-LD"):
        heading = f"Reuse a {subject} worker"
        (work / "reuse.py").write_text(
            load_wheel + client_example("python", "python", heading),
            encoding="utf8",
        )
        (work / "reuse.mjs").write_text(client_example("javascript", "js", heading), encoding="utf8")
        (work / "src/main.rs").write_text(client_example("rust", "rust", heading), encoding="utf8")
        for output in (
            run(sys.executable, "-I", "-S", "-B", "reuse.py"),
            run("node", "reuse.mjs"),
            run("cargo", "run", "--quiet", "--offline"),
        ):
            if subject == "JSON-LD":
                if output.splitlines() != ["/story", "invalid_json", "/story"]:
                    raise ValueError("JSON-LD worker lost a pointer or a script issue")
            elif not output.startswith("# Routes\n") or "Bay" not in output or "Menu" in output:
                raise ValueError("Markdown session example did not preserve the heading and body")
        print(f"Python, Node.js and Rust {subject} session examples passed")

    for name, result, expected in (
        ("Python", python_out, ["FN-01 29.0 recovered", "FN-01 None conflict"]),
        ("Node.js", node_out, ["FN-01 29 recovered", "FN-01 null conflict"]),
        ("Rust", rust_out, ["FN-01 29.0 Recovered", 'FN-01 null Review("conflict")']),
    ):
        if result.splitlines() != expected:
            raise ValueError(f"{name} guide produced unexpected prices or statuses: {result!r}")
        print(f"{name} release session recovered 29 and withheld the conflicting price")

    check_prose(work, load_wheel, run)
    print("Python, Node.js and Rust prose sessions rendered Markdown from HTML larger than 2 MiB")

    heading = "Stream live pages"
    check_crawl(work, env, load_wheel + client_example("python", "python", heading),
                "crawl.py", [sys.executable, "-I", "-S", "-B", "-u", "crawl.py"])
    check_crawl(work, env, client_example("javascript", "js", heading),
                "crawl.mjs", ["node", "crawl.mjs"])
    check_crawl(work, env, client_example("rust", "rust", heading),
                "src/main.rs", ["cargo", "run", "--quiet", "--offline"])
    print("Python, Node.js and Rust streamed the catalog before the product response")
    if pool is not None:
        sys.path.insert(0, str(ROOT / "scripts"))
        from check_crawl_schedule import examples as schedule_examples
        from check_crawl_readers import examples as reader_examples
        schedule_examples(work, binary, pool, load_wheel)
        reader_examples(work, binary, pool, load_wheel)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--pool", type=Path, help="Verify streaming with the matching HTTPS helper")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        pool = args.pool.resolve(strict=True) if args.pool is not None else None
        exercise(args.directory.resolve(strict=True), args.binary.resolve(strict=True), Path(temp), pool)
