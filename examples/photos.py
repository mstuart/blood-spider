"""Preview or download image matches from an authorized site with Blood Spider."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.parse import urldefrag, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from urllib.robotparser import RobotFileParser


AGENT = "BloodSpider"
MAX_IMAGE = 10 * 1024 * 1024


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def origin(url):
    u = urlsplit(url)
    if u.scheme not in ("http", "https") or not u.hostname or u.username is not None:
        raise ValueError("expected an HTTP(S) URL without credentials")
    return u.scheme, u.hostname, u.port if u.port is not None else (443 if u.scheme == "https" else 80)


def discover(args):
    allowed = origin(args.url)
    with tempfile.TemporaryDirectory() as tmp:
        stats = Path(tmp) / "stats.json"
        command = [args.spider, "crawl", args.url, "--depth", str(args.depth),
                   "--limit", str(args.limit), "--css", args.css, "--attr", args.attr,
                   "--stats", str(stats)]
        result = subprocess.run(command, stdout=subprocess.PIPE, timeout=180)
        if result.returncode not in (0, 1) or not stats.is_file():
            raise ValueError("crawl failed, check the URL, selector and Spider version")
        stats = json.loads(stats.read_bytes())
        if stats["failed"] or stats["pending"]:
            raise ValueError("crawl incomplete, check failed pages or raise --limit")
        rows = json.loads(result.stdout)
    matches = {}
    skipped = 0
    for row in rows:
        raw = ((row.get("data") or {}).get("value") or "").strip()
        if not row["ok"] or not raw or raw.startswith("#") or "\\" in raw:
            skipped += 1
            continue
        try:
            url = urldefrag(urljoin(row["source"], raw)).url
            if origin(url) != allowed:
                skipped += 1
                continue
        except ValueError:
            skipped += 1
            continue
        matches.setdefault(url, {"url": url, "source": row["source"]})
    if not matches:
        raise ValueError("no same-origin matches, check --css and --attr against the saved HTML")
    return {"pages": stats["succeeded"], "pages_skipped": stats["skipped"],
            "depth": args.depth, "limit": args.limit, "excluded": skipped,
            "references": len(rows), "duplicates": len(rows) - skipped - len(matches),
            "photos": list(matches.values())}


def read(opener, url, limit):
    req = Request(url, headers={"User-Agent": AGENT, "Accept-Encoding": "identity"})
    with opener.open(req, timeout=15) as reply:
        data = reply.read(limit + 1)
        if reply.status != 200 or len(data) > limit:
            raise ValueError("unexpected HTTP status or size limit exceeded")
        return reply.headers.get_content_type(), data


def rules(opener, url):
    policy = RobotFileParser()
    try:
        _, raw = read(opener, urljoin(url, "/robots.txt"), 512 * 1024)
    except HTTPError as exc:
        if exc.code not in (404, 410):
            raise
        raw = b""
    text = raw.decode("utf-8-sig")
    for line in text.splitlines():
        key, _, path = line.partition("#")[0].partition(":")
        if key.strip().lower() == "disallow" and ("*" in path or "$" in path):
            raise ValueError("cannot evaluate wildcard robots rules for image downloads")
    policy.parse(text.splitlines())
    if (policy.crawl_delay(AGENT) or 0) > 60:
        raise ValueError("robots crawl delay exceeds one minute, stopping")
    return policy


def extension(mime, data):
    signatures = {"image/png": (b"\x89PNG\r\n\x1a\n", "png"),
                  "image/jpeg": (b"\xff\xd8\xff", "jpg"),
                  "image/gif": (b"GIF8", "gif")}
    if mime == "image/webp" and data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "webp"
    if mime in signatures and data.startswith(signatures[mime][0]):
        return signatures[mime][1]
    raise ValueError("expected a PNG, JPEG, GIF or WebP with a matching content type")


def save(args, report):
    if len(report["photos"]) > 100:
        raise ValueError("more than 100 images, narrow --css or --depth")
    opener = build_opener(ProxyHandler({}), NoRedirect())
    policy = rules(opener, args.url)
    delay = max(0.25, policy.crawl_delay(AGENT) or 0)
    for photo in report["photos"]:
        if not policy.can_fetch(AGENT, photo["url"]):
            raise ValueError("robots.txt disallows a matching image")
    created = []
    args.output.mkdir(mode=0o700)
    try:
        total = 0
        for i, photo in enumerate(report["photos"], 1):
            time.sleep(delay)
            mime, data = read(opener, photo["url"], MAX_IMAGE)
            total += len(data)
            if total > 100 * 1024 * 1024:
                raise ValueError("image set exceeds 100 MiB")
            name = f"photo-{i:03d}.{extension(mime, data)}"
            with (args.output / name).open("xb") as stream:
                created.append(args.output / name)
                stream.write(data)
            photo["file"] = name
        with (args.output / "manifest.json").open("x", encoding="utf-8") as stream:
            created.append(args.output / "manifest.json")
            json.dump(report, stream, indent=2)
            stream.write("\n")
    except BaseException:
        for path in created:
            path.unlink(missing_ok=True)
        try:
            args.output.rmdir()
        except OSError:
            pass  # Never remove unrelated files added by another process.
        raise


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("url", help="start page on a site you may crawl")
    cli.add_argument("--css", required=True, help="image selector, for example 'figure.plant img'")
    cli.add_argument("--attr", default="src", help="one URL per image, e.g. src or data-src")
    cli.add_argument("--output", type=Path, help="new folder for downloads, omit to preview")
    cli.add_argument("--depth", type=int, default=1, help="links from start page (default 1)")
    cli.add_argument("--limit", type=int, default=20, help="page budget (default 20)")
    local = "./spider.exe" if os.name == "nt" else "./spider"
    default = local if Path(local).is_file() else "spider"
    cli.add_argument("--spider", default=os.getenv("SPIDER_BIN", default), help="Spider executable")
    args = cli.parse_args()
    if not 0 <= args.depth <= 5 or not 1 <= args.limit <= 100:
        cli.error("use depth 0–5 and limit 1–100")
    if args.output and os.path.lexists(args.output):
        cli.error("choose a new output folder")
    try:
        report = discover(args)
        if args.output:
            save(args, report)
    except FileNotFoundError as exc:
        if exc.filename == args.spider:
            cli.exit(1, "photos: Spider not found, set --spider to the CLI path\n")
        cli.exit(1, "photos: check the output parent directory\n")
    except (OSError, ValueError, HTTPException, subprocess.SubprocessError) as exc:
        cli.exit(1, f"photos: {exc}\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
