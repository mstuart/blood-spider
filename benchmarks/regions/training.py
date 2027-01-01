"""Select offline training pages from an authorized WebMainBench JSONL or gzip file.

Run with the Python 3.12 audit environment and --full PATH. The retained sites
of both WebMainBench benchmarks are off limits. The only eligible exclusion is
"prior site", so this split has no independence guarantee for earlier external
benchmarks. No page text, URLs, or reference tokens are written to disk.
"""

import argparse
import json
import sys
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import screen
from webmain import run as articles
from webmain.run import digest, require

# Pin the whole manifest. The original region commitment covers retained rows
# only, while this selection also depends on every exclusion reason.
REGIONS = "354c8c6e8282c8ffd7fe5cfeeb0e3e34d28aa0b0eda4f53e14347960c67752e0"
TRAINING = "d94b9043d3b0d7d60d07f793d972305d514ce51a9bf7c7d1a47df35c0bb69181"


def manifest(path, expected):
    raw = path.read_bytes()
    require(digest(raw) == expected, f"changed manifest at {path}")
    return json.loads(raw)


def inventory():
    regions = manifest(HERE / "manifest.json", REGIONS)
    require(regions["source"] == screen.PIN, "wrong source")
    require(regions["audit"] == digest(Path(screen.__file__).read_bytes()), "screen changed")
    groups = manifest(articles.MANIFEST, articles.PIN)["groups"]
    return regions["excluded"], (regions["retained"], groups["development"], groups["reserve"])


def select(source, excluded, groups):
    """Yield eligible records in source order, checking both definitions of a site."""
    blocked = {key for group in groups for key in group}
    sites = {row[0] for group in groups for row in group.values()}
    html = {row[1] for group in groups for row in group.values()}
    for key, item in source:
        if excluded.get(key) != ["prior site"] or key in blocked:
            continue
        # screen.candidate normalizes hostnames first. webmain.select_pages
        # extracts the domain from the URL directly. Neither salts the site
        # digest (the old salt only chooses development versus reserve).
        url = item["url"]
        domain = screen.old.audit.site(urlsplit(url).hostname)
        require(domain and domain == screen.old.audit.extract_domain(url), "ambiguous training site")
        site = digest(domain)
        if site in sites or digest(item["html"]) in html:
            continue
        clean = screen.scrub(screen.parse(item["html"]))
        words = screen.gold(item["main_html"])
        yield key, site, clean, words


def records(path):
    require(sys.version_info[:2] == (3, 12), "use Python 3.12")
    screen.old.checked_versions()
    yield from select(screen.pages(Path(path)), *inventory())


def pages(path):
    """Yield (hashed track ID, scrubbed HTML, gold tokens) without any site metadata."""
    for key, _, clean, words in records(path):
        yield key, clean, words


def report(path):
    rows = {
        key: [site, digest(clean), screen.news.commitment(words)]
        for key, site, clean, words in records(path)
    }
    commitment = screen.news.commitment(rows)
    require(commitment == TRAINING, "training membership, HTML, or labels changed")
    return {"pages": len(rows), "sites": len({row[0] for row in rows.values()}), "commitment": commitment}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", required=True, type=Path)
    print(json.dumps(report(parser.parse_args().full), sort_keys=True))
