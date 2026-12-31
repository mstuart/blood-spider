"""Check response decoding and streamed ownership on loopback. Pass a Spider binary."""

import json
from pathlib import Path
import subprocess
import sys

from network import KeepAlive, server


def cases():
    # Exercise the same declarations below and above the 16 KiB cutoff.
    for size in (0, 16384):
        text = "Éire – جسر – 水" + "x" * size
        utf8 = text.encode()
        yield utf8, None, text
        yield utf8, "UtF-8", text
        yield b"\xef\xbb\xbf" + utf8, None, text
        yield b"\xef\xbb\xbf" + utf8, "utf-8", text
        for encoding in ("utf-16", "utf-32"):
            yield text.encode(encoding), None, text

        padding = "x" * size
        # An invalid UTF-8 sequence still gets the normal decoder's fallback.
        yield padding.encode() + b"\x80\xe9", "UTF-8", padding + "€é"
        yield padding.encode() + b"\x80\xe9", None, padding + "€é"
        # These bytes are valid in both encodings and produce different text.
        ambiguous = "é" + padding
        yield ambiguous.encode(), "windows-1252", "Ã©" + padding
        for prefix in ("<MeTa CHARSET=windows-1252>", "< \tMETA charset=windows-1252>",
                       '<?xml version="1.0" encoding="windows-1252"?>',
                       "<b></b>" * 70 + "<meta charset=windows-1252>"):
            wire = (prefix + ambiguous).encode()
            yield wire, None, prefix + "Ã©" + padding
            yield wire, "UTF-8", prefix + ambiguous
    yield b"", None, ""
    yield b"x" * 1460000 + b"<", None, "x" * 1460000 + "<"


PAGES = list(cases())
INDEX = "".join(f'<a href="/{i}">next</a>' for i in range(len(PAGES)))


class EncodedPages(KeepAlive):
    def do_GET(self):
        if self.path == "/robots.txt":
            data, charset = b"User-agent: *\nAllow: /\n", None
        elif self.path == "/":
            data, charset = INDEX.encode(), None
        else:
            data, charset, _ = PAGES[int(self.path[1:])]
        self.send_response(200)
        self.send_header("Content-Type", "text/html" + ("; charset=" + charset if charset else ""))
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def main():
    binary = Path(sys.argv[1]).resolve(strict=True)
    expected = [("/", INDEX), *[(f"/{i}", text) for i, (_, _, text) in enumerate(PAGES)]]
    with server(EncodedPages) as site:
        for mode in ([], ["--stream", "--window", "16"]):
            args = [binary, "crawl", site.url + "/", "--depth", "1", "--jobs", "4",
                    "--delay-ms", "0", "--retries", "0", *mode]
            result = subprocess.run(args, capture_output=True, timeout=30, check=True)
            rows = [json.loads(line) for line in result.stdout.splitlines()] if mode else json.loads(result.stdout)
            for row, (path, text) in zip(rows, expected, strict=True):
                assert row["url"] == site.url + path and row["html"] == text, (path, mode)
    print(f"Verified {len(PAGES)} response encodings in buffered and streaming crawls")


if __name__ == "__main__":
    main()
