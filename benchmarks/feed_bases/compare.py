"""Compare saved feed imports with explicit expected URLs and feedparser 6.0.12."""

import argparse
import io
import json
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urldefrag

import feedparser

ROOT = Path(__file__).resolve().parents[2]
SOURCE = "https://example.org/feeds/latest.xml"
SITE = "https://example.org"


def rss(items, root="", channel=""):
    return f"""<rss version="2.0" {root}><channel {channel}><title>Daily</title>
    <link>https://publisher.test/</link><description>Daily news</description>{items}</channel></rss>"""


CASES = [
    ("absolute", rss(f"<item><link>{SITE}/a</link></item>"), None, [SITE + "/a"]),
    (
        "rss-root",
        rss("<item><link>a</link></item>", 'xml:base="https://example.org/news/"'),
        None,
        [SITE + "/news/a"],
    ),
    (
        "rss-channel",
        rss(
            "<item><link>one</link></item><item><link>/two</link></item>",
            'xml:base="https://example.org/news/"',
            'xml:base="../events/"',
        ),
        None,
        [SITE + "/events/one", SITE + "/two"],
    ),
    (
        "rss-siblings",
        rss(
            """<item xml:base="en/"><link xml:base="books/">a?x=1&amp;y=2</link></item>
            <item><link>b</link></item>""",
            'xml:base="https://example.org/"',
        ),
        None,
        [SITE + "/en/books/a?x=1&y=2", SITE + "/b"],
    ),
    (
        "rdf",
        """<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
            xmlns="http://purl.org/rss/1.0/" xml:base="https://example.org/news/">
            <item rdf:about="https://example.org/news/article">
            <title>Article</title><link>article</link></item></rdf:RDF>""",
        None,
        [SITE + "/news/article"],
    ),
    (
        "rss-retrieval",
        rss("<item><link>one</link></item><item><link>../two</link></item>"),
        SOURCE,
        [SITE + "/feeds/one", SITE + "/two"],
    ),
    (
        "atom-retrieval",
        (ROOT / "examples/import/relative.xml").read_text(encoding="utf-8"),
        SOURCE,
        [SITE + "/catalog/a", SITE + "/catalog/sale/b"],
    ),
    (
        "atom-override",
        """<feed xmlns="http://www.w3.org/2005/Atom" xml:base="https://other.test/">
            <entry><link href="story"/></entry></feed>""",
        SOURCE,
        ["https://other.test/story"],
    ),
]


def check(binary):
    matched = []
    failures = {}
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "feed.xml"
        for name, doc, base, expected in CASES:
            data = doc.encode()
            headers = {"content-type": "application/xml"}
            if base:
                headers["content-location"] = base
            feed = feedparser.parse(io.BytesIO(data), response_headers=headers)
            assert not feed.bozo, (name, feed.bozo_exception)
            peer = list(
                dict.fromkeys(urldefrag(entry.link).url for entry in feed.entries)
            )
            assert peer == expected, (name, peer, expected)
            path.write_bytes(data)
            cmd = [binary, "seeds", path, "--from", "feed"]
            if base:
                cmd.extend(["--base-url", base])
            result = subprocess.run(cmd, check=False, capture_output=True, timeout=10)
            if result.returncode == 0 and json.loads(result.stdout) == expected:
                matched.append(name)
            else:
                failures[name] = {
                    "exit": result.returncode,
                    "stdout": result.stdout.decode()[:256],
                }
    print(
        json.dumps(
            {
                "feedparser": feedparser.__version__,
                "total": len(CASES),
                "matched": matched,
                "failures": failures,
            }
        )
    )
    return bool(failures)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    raise SystemExit(check(parser.parse_args().binary.resolve(strict=True)))
