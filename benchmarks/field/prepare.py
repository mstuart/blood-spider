"""Build a fixed corpus without extracting any arbitrary archive paths."""
import argparse
from collections import Counter
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import tarfile

ARCHIVE = "73c132efead54b62ecbda1f706a7d29c8abea8cfcbac68394eaa30d0ccca6d62"


class Title(HTMLParser):
    def __init__(self):
        super().__init__()
        self.inside = False
        self.text = []
        self.starts = 0

    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self.inside = True
            self.starts += 1

    def handle_endtag(self, tag):
        if tag == "title":
            self.inside = False

    def handle_data(self, data):
        if self.inside:
            self.text.append(data)


def build(source, dest):
    if sha256(source.read_bytes()).hexdigest() != ARCHIVE:
        raise ValueError("expected the official Rust 1.85.1 Linux x86-64 documentation archive")
    dest.mkdir(exist_ok=True)
    pages, names = {}, set()
    with tarfile.open(source, "r|xz") as tf:
        for info in tf:
            if not info.isfile() or not info.name.endswith(".html") or not 1024 <= info.size <= 524288:
                continue
            body = tf.extractfile(info).read().decode("utf-8")
            head, end, _ = body.partition("</head>")
            if not end or re.search(r'http-equiv=["\']?refresh', head, re.I):
                continue
            parser = Title()
            parser.feed(head)
            parser.close()
            title = " ".join("".join(parser.text).split())
            if parser.starts != 1 or parser.inside or not title or title in names:
                continue
            name = info.name.split("/html/")[-1]
            names.add(title)
            pages[sha256(name.encode()).hexdigest()] = (name, title, body)
    if len(pages) < 10000:
        raise ValueError(len(pages))
    order = sorted(pages)[:10000]
    counts = Counter()
    with (dest / "pages.jsonl").open("wb") as out, (dest / "labels.jsonl").open("wb") as labels:
        for idx in order:
            name, title, html = pages[idx]
            counts[name.split("/")[0]] += 1
            out.write((json.dumps(html, ensure_ascii=False) + "\n").encode())
            labels.write((json.dumps([name,title], ensure_ascii=False) + "\n").encode())
    print(json.dumps(dict(archive=ARCHIVE, available=len(pages), selected=len(order),
                          sections=dict(counts), input_bytes=(dest / "pages.jsonl").stat().st_size,
                          inputs=sha256((dest / "pages.jsonl").read_bytes()).hexdigest(),
                          labels=sha256((dest / "labels.jsonl").read_bytes()).hexdigest()), indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    build(args.archive, args.destination)
