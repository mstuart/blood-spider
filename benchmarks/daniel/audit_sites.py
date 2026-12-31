"""Select DAnIEL news pages using SELECTION.md. No reader runs or scores."""

import argparse
import html
import json
import re
import sys
import tarfile
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from webmain.run import digest, ngrams, require, tokens

PLAN = "dc43e90170310310dab7fbe5c53d8b063d8488d2340c2f8f5d71c8f39156a4f5"
REV = "be875ce12ad9e23ef68ef7f3b0605db6d06bcdb1"
TREE = "2301eeead93c5640af5fad192bd9478198a767fc33d605fb70d28063f46b538d"
PREFIX = f"waddle-{REV}/corpora/Corpus_daniel_v2.1/"
LANGUAGES = {"English": 475, "Chinese": 401, "Greek": 273, "Polish": 274, "Russian": 266}
COUNTS = {"earlier": 1333, "dragnet": 500, "dev": 1497, "test": 511, "webmain": 545}


def commitment(value):
    return digest(json.dumps(value, sort_keys=True, separators=(",", ":")))


def source(path):
    # Only read regular files in the corpus directory. Never unpack paths to disk.
    files = {}
    size = 0
    with tarfile.open(path, "r|gz") as archive:
        for entry in archive:
            if not entry.isfile() or not entry.name.startswith(PREFIX):
                continue
            name = entry.name[len(PREFIX) :]
            size += entry.size
            require(size <= 150_000_000 and len(files) < 3810 and name not in files, "unexpected archive")
            files[name] = archive.extractfile(entry).read()
    require(commitment({k: digest(v) for k, v in files.items()}) == TREE, "DAnIEL corpus changed")
    metadata = json.loads(files["doc_lg.json"])
    keys = sorted(k[5:] for k in files if k.startswith("html/"))
    require(Counter(metadata[k] for k in keys) == LANGUAGES, "language map changed")
    for key in keys:
        yield key, metadata[key], files["html/" + key].decode(), files["reference/" + key].decode()


def reference(raw):
    lines = []
    pos = 0
    for match in re.finditer(r"<p>([^<>]*)</p>", raw):
        if raw[pos : match.start()].strip():
            return None
        lines.append(html.unescape(match[1]))
        pos = match.end()
    if not lines or raw[pos:].strip():
        return None
    return tokens(" ".join(lines))


def dom_tokens(doc):
    for node in doc.xpath("//script|//style|//noscript|//template"):
        node.drop_tree()
    return tokens(" ".join(doc.itertext()))


def supported(words, body):
    unigram = sum((Counter(words) & Counter(body)).values())
    four = sum((ngrams(words, 4) & ngrams(body, 4)).values())
    return 5 * unigram >= 4 * len(words) and 2 * four >= len(words) - 3


class Overlap:
    def __init__(self):
        self.excluded = defaultdict(set)
        self.indexes = defaultdict(lambda: defaultdict(set))
        self.sizes = {}
        self.sites = {}
        self.contaminated = set()

    def add(self, key, site, identifier, raw, words):
        self.sites[key] = site
        for reason, value in (("site", site), ("identifier", identifier), ("html", digest(raw))):
            self.indexes[reason][value].add(key)
        if words:
            self.indexes["reference"][commitment(words)].add(key)
            phrases = {tuple(words[i : i + 12]) for i in range(0, len(words) - 11, 12)}
            self.sizes[key] = len(phrases)
            for phrase in phrases:
                self.indexes["phrases"][phrase].add(key)

    def flag(self, key, reason, other=None):
        if other == key:
            return
        if other is None:
            self.contaminated.add(self.sites[key])
            self.excluded[key].add("prior " + reason)
        else:
            for item in (key, other):
                self.excluded[item].add("internal " + reason)

    def copies(self):
        for reason in ("identifier", "html", "reference"):
            for group in self.indexes[reason].values():
                if len(group) > 1:
                    for key in group:
                        self.excluded[key].add("internal " + reason)

    def overlap(self, words, other=None):
        if not words:
            return
        for key in self.indexes["reference"].get(commitment(words), ()):
            self.flag(key, "reference", other)
        phrases = self.indexes["phrases"]
        shared = Counter()
        seen = set()
        for i in range(len(words) - 11):
            phrase = tuple(words[i : i + 12])
            if phrase in phrases and phrase not in seen:
                shared.update(phrases[phrase])
                seen.add(phrase)
        for key, n in shared.items():
            if n >= 3 and n * 2 >= self.sizes[key]:
                self.flag(key, "phrases", other)

    def previous(self, sites, raw, reference, body):
        for site in sites:
            for key in self.indexes["site"].get(site, ()):
                self.flag(key, "site")
        for key in self.indexes["html"].get(digest(raw), ()):
            self.flag(key, "html")
        if reference:
            self.overlap(tokens(reference))
        self.overlap(body)

    def propagate(self):
        for key, site in self.sites.items():
            if site in self.contaminated and not any(s.startswith("prior ") for s in self.excluded[key]):
                self.excluded[key].add("prior overlap on same site")


def audit_sites(args):
    from webmain import select_pages as old

    require(sys.version_info[:2] == (3, 12), "use Python 3.12 for the full audit")
    ids, site = old.audit.ids, old.audit.site
    readability = old.prepare.readability
    old.checked_versions()
    require(digest((HERE / "SELECTION.md").read_bytes()) == PLAN, "selection plan changed")
    matches = Overlap()
    rows = {}
    for name, language, raw, label in source(args.archive):
        _, host, identifier = name.split("_")
        key = digest(name)
        actual = site(host)
        _, sites, doc = ids(raw.encode(), "https://" + host)
        if not actual or sites != {actual}:
            matches.excluded[key].add("missing or conflicting site")
        words = reference(label)
        if words is None:
            matches.excluded[key].add("malformed reference")
        elif len(words) < 36:
            matches.excluded[key].add("short reference")
        elif not supported(words, dom_tokens(doc)):
            matches.excluded[key].add("low source support")
        matches.add(key, actual, identifier, raw, words)
        rows[key] = [language, digest(actual or ""), digest(raw), digest(label), len(words or [])]
    matches.copies()
    for name, _, raw, label in source(args.archive):
        key = digest(name)
        _, _, doc = ids(raw.encode(), "https://" + name.split("_")[1])
        matches.overlap(reference(label), key)
        matches.overlap(dom_tokens(doc), key)

    counts = Counter()

    def prior(group, url, body, label):
        counts[group] += 1
        _, sites, doc = ids(body, url)
        matches.previous(sites, body, label, dom_tokens(doc))

    checked = set()
    for group, url, body, label in old.audit.legacy(args):
        if group == "earlier":
            checked.add(digest(body))
        prior(group, url, body, label)
    expected = set.union(*readability.previous_inputs().values())
    expected.update(row[1] for row in json.loads(readability.RESULTS.read_bytes())["pages"])
    require(checked == expected and len(checked) == 1333, "prior pages changed")
    for group, _, _, url, label, body, _ in old.audit.wcxb(args.wcxb):
        prior(group, url, body, label)
    for _, item in old.pages(args.webmain):
        prior("webmain", item["url"], item["html"].encode(), item["groundtruth_content"])
    require(counts == COUNTS, "incomplete audit")
    matches.propagate()
    excluded = {k: sorted(reasons) for k, reasons in matches.excluded.items() if reasons}
    kept = {k: v for k, v in rows.items() if k not in excluded}
    return {
        "plan": PLAN,
        "revision": REV,
        "tree": TREE,
        "prior": COUNTS,
        "webmain": old.PIN,
        "wcxb": old.audit.REV,
        "columns": ["language", "site_sha256", "html_sha256", "reference_sha256", "tokens"],
        "retained": kept,
        "commitment": commitment(kept),
        "excluded": excluded,
    }


def show(data):
    pages = list(data["retained"].values())
    print(len(pages), "pages on", len({v[1] for v in pages}), "sites", data["commitment"])
    for lang, n in LANGUAGES.items():
        selected = [r for r in pages if r[0] == lang]
        print(lang, len(selected), "of", n, "pages on", len({r[1] for r in selected}), "sites")
    print("Exclusions", Counter(r for group in data["excluded"].values() for r in group))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("archive", "articles", "snippets", "readability", "dragnet", "wcxb", "webmain", "output"):
        parser.add_argument("--" + name, required=True, type=Path)
    options = parser.parse_args()
    data = audit_sites(options)
    show(data)
    with options.output.open("x") as out:
        json.dump(data, out, sort_keys=True, indent=2)
        out.write("\n")
