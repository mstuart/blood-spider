"""Rebuild the collection sample from metadata, target labels and legacy domain checks."""

import argparse
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

from courlan import extract_domain

BASE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(BASE / name) for name in ("wcxb", "unseen", "reserved")]
import audit
import prepare
from preselect import INDEX, REV, digest, preselect, require, save, site
from quality.run import checked_versions

TYPES = ("listing", "collection")


def legacy_domains(args):
    sites, earlier = set(), set()
    seen = Counter()
    for source, url, raw, _ in audit.legacy(args):
        seen[source] += 1
        if source == "earlier":
            earlier.add(digest(raw))
        _, domains, _ = audit.ids(raw, url)
        sites.update(map(digest, domains))
    expected = set.union(*prepare.readability.previous_inputs().values())
    expected.update(row[1] for row in json.loads(prepare.readability.RESULTS.read_bytes())["pages"])
    require(earlier == expected and len(expected) == 1333, "prior inputs changed")
    require(seen == {"earlier": 1333, "dragnet": 500}, "prior coverage")
    return sites


def prepare_sample(args):
    checked_versions()
    pool = json.loads((BASE / "reserved/preselection.json").read_bytes())
    require(preselect(args.wcxb) == pool, "reserved article pool changed")
    git = ["git", "--no-replace-objects", "-C", args.wcxb]
    index = subprocess.check_output([*git, "cat-file", "blob", REV + ":metadata.json"])
    require(digest(index) == INDEX, "metadata changed")
    records = json.loads(index)["files"]
    tree = subprocess.check_output([*git, "ls-tree", "-r", REV]).decode().splitlines()
    objects = {}
    for line in tree:
        entry, path = line.split("\t", 1)
        m = re.fullmatch(r"(dev|test)/html/(\d+)\.html\.gz", path)
        if m:
            objects[m.groups()] = entry.split()[-1]
    frequency = Counter(objects.values())
    legacy = legacy_domains(args)
    test = {site(r) for r in records.values() if r["split"] == "test"}
    other = {site(r) for r in records.values() if r["split"] == "dev" and r["page_type"] not in TYPES}
    require(set(pool["rows"].values()) <= other, "reserved domains not covered")
    output = {}
    for split, name in (("test", "development"), ("dev", "evaluation")):
        rows, excluded = {}, {}
        candidates, retained = Counter(), Counter()
        for key, meta in sorted(records.items()):
            kind = meta["page_type"]
            if meta["split"] != split or kind not in TYPES:
                continue
            candidates[kind] += 1
            domain = site(meta)
            oid = objects[split, key]
            problems = []
            if split == "dev":
                for sites, reason in ((test, "test domain"), (other, "other dev domain"),
                                      (legacy, "legacy domain")):
                    if domain in sites:
                        problems.append(reason)
                if frequency[oid] > 1:
                    problems.append("duplicate object")
            # No WCXB HTML access. Only read unambiguous listing and collection labels.
            path = f"{REV}:{split}/ground-truth/{key}.json"
            raw = subprocess.check_output([*git, "cat-file", "blob", path])
            data = json.loads(raw)
            label = data["_internal"]["page_type"]
            if isinstance(label, dict):
                label = label["primary"]
            if label != kind:
                problems.append("type mismatch")
            if not domain or domain != digest(extract_domain(data.get("url") or "") or ""):
                problems.append("domain mismatch")
            item = data.get("ground_truth") or {}
            ref = item.get("main_content") or ""
            words = len(re.findall(r"\w+", ref.lower()))
            if not words:
                problems.append("empty reference")
            if problems:
                excluded[key] = [kind, problems]
                continue
            retained[kind] += 1
            rows[key] = [kind, domain, oid, digest(raw), digest(ref), words,
                         len(prepare.articles.TOKEN.findall(ref)), len(item["with"]), len(item["without"])]
        output[name] = dict(split=split, candidates=candidates, retained=retained, excluded=excluded,
                            domains=len({row[1] for row in rows.values()}), rows=rows)
    require(output["development"]["retained"] == {"listing": 39, "collection": 33}, "development drift")
    return dict(wcxb=REV, index=INDEX, shared_ids=pool["excluded_shared_ids"], legacy_domains=len(legacy),
                legacy_sha256=digest("\n".join(sorted(legacy))),
                columns=["kind", "domain_sha256", "html_gz_git_oid", "label_sha256", "reference_sha256",
                         "lowercase_words", "tokens", "required", "unwanted"], **output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("wcxb", "articles", "snippets", "readability", "dragnet", "output"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    data = prepare_sample(args)
    for key in ("development", "evaluation"):
        group = data[key]
        print(key, group["candidates"], group["retained"], group["domains"], "domains")
        print(Counter(reason for _, reasons in group["excluded"].values() for reason in reasons))
    save(args.output, data)
