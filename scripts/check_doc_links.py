"""Check built documentation and README links offline. Run after building docs/."""

import argparse
from functools import cache
from html.parser import HTMLParser
from pathlib import Path
import re
import sys
from urllib.parse import unquote, urljoin, urlsplit


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.ids = set()
        self.links = []
        self.feed(path.read_text(encoding="utf-8"))
        self.close()

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if key == "id" or (tag == "a" and key == "name"):
                self.ids.add(value)
            if key in ("href", "src") and value:
                self.links.append((self.getpos()[0], value))


@cache
def markdown(path):
    """Read inline links and GitHub-style heading IDs used by this repository."""
    ids, links = set(), []
    fence = None
    for line, text in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if fence:
            if text.strip() == fence:
                fence = None
            continue
        if match := re.match(r"^ {0,3}(```+|~~~+)", text):
            fence = match[1]
            continue
        if heading := re.match(r"^#{1,6} +(.+)", text):
            slug = re.sub(r"[^\w -]", "", heading[1].strip().lower()).replace(" ", "-")
            anchor = slug
            count = 0
            while anchor in ids:
                count += 1
                anchor = f"{slug}-{count}"
            ids.add(anchor)
        text = re.sub(r"`[^`]*`", "", text)
        links.extend((line, url) for url in re.findall(r"\]\(([^)\s]+)", text))
    return ids, links


def issue(root, target, fragment, pages):
    if not target.is_relative_to(root) or not target.exists():
        return "missing destination"
    if not fragment:
        return None
    if target in pages:
        if fragment not in pages[target].ids:
            return f"missing element #{fragment} in {target.relative_to(root)}"
        return None
    if target.is_dir():
        target /= "README.md"
        if fragment == "readme" and target.is_file():
            return None
    if target.suffix == ".md" and (not target.is_file() or fragment not in markdown(target)[0]):
        return f"missing heading #{fragment} in {target.relative_to(root)}"
    return None


def check(root):
    dist = root / "docs/dist"
    readme = root / "README.md"
    pages = {path: Page(path) for path in sorted(dist.glob("*.html"))}
    if not pages:
        raise SystemExit(f"No HTML pages in {dist}. Build the documentation first.")
    if not readme.is_file():
        raise SystemExit(f"Missing {readme}")

    # GitHub source links resolve against this checkout, including directory READMEs.
    sources = {path: page.links for path, page in pages.items()}
    for path in (
        readme, root / "docs/README.md", root / "examples/README.md", root / "CONTRIBUTING.md",
        root / "CAPABILITIES.md", root / "docs/llms.txt", dist / "llms.txt", *sorted(dist.glob("*.md")),
    ):
        sources[path] = markdown(path)[1]
    errors = checked = 0
    for source, links in sources.items():
        for line, href in links:
            url = urlsplit(href)
            path, fragment = unquote(url.path), unquote(url.fragment)
            if source.parent != dist:
                if url.scheme or url.netloc or path.startswith("/"):
                    continue
                target = source.parent / path if path else source
            elif url.hostname == "github.com" and (match := re.fullmatch(
                r"/mstuart/blood-spider/(?:blob|tree)/main/(.*)", path
            )):
                target = root / match[1]
            elif not url.scheme and not url.netloc:
                route = urljoin("/" + source.name, url.path)
                target = dist / unquote(route).lstrip("/")
                if route.endswith("/"):
                    target /= "index.html"
            else:
                continue

            checked += 1
            if problem := issue(root, target.resolve(), fragment, pages):
                errors += 1
                print(f"{source.relative_to(root)}:{line}: {href}: {problem}", file=sys.stderr)
    print(f"Checked {checked} links across {len(pages)} HTML pages and {len(sources) - len(pages)} Markdown documents and indexes. Found {errors} errors.")
    return int(bool(errors))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1],
                        help="checkout containing README.md and docs/dist/")
    sys.exit(check(parser.parse_args().root.resolve()))
