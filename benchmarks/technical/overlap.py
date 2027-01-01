"""Extend the offline article inventory without running a reader.

Populate a daniel.audit_sites.Overlap with candidates and normalized URL keys
first. Pass the path arguments of ispras.screen.prior plus args.ispras, the
pinned Russian extraction file. prior() flags matches and returns record counts
by collection. Call matches.propagate() after all checks to exclude whole sites.

The extra site rule has no page inventory and adds no records to the counts.
Incomplete source URLs, invalid labels and unrecorded development pages limit
coverage. This screen cannot establish independence from third-party training.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ispras import screen as ispras

PRIOR = {**ispras.PRIOR, "ispras": ispras.COUNT}

# ../field/README.md and ../titles/README.md document the same 10,000
# Rust 1.85.1 title inputs. Exclude the site once without counting them as articles.
EXTRA_SITES = {"rust-lang.org": "Rust documentation title benchmark"}


def prior(matches, args):
    """Check all 15,030 prior records, including exclusions from each screen."""
    ispras.prior(matches, args)
    seen = set()
    for key, record in ispras.source(args.ispras):
        ispras.require(key not in seen, "duplicate ISPRAS record")
        seen.add(key)
        text, _ = ispras.reference(record["labels"])
        raw = record["html"].encode()
        try:
            links, sites, doc = ispras.old.audit.ids(raw, record["url"])
            body = ispras.news.dom_tokens(doc)
        except ispras.ParserError:
            # A rejected page can still match by explicit URL, HTML or reference.
            links, sites, _ = ispras.old.audit.ids(b"<html></html>", record["url"])
            body = []
        for link in links:
            for candidate in matches.indexes["url"].get(link, ()):
                matches.flag(candidate, "url")
        matches.previous(sites, raw, text, body)

    counts = {**ispras.PRIOR, "ispras": len(seen)}
    ispras.require(counts == PRIOR and sum(counts.values()) == 15_030, "incomplete prior audit")
    for site, reason in EXTRA_SITES.items():
        for candidate in matches.indexes["site"].get(site, ()):
            matches.flag(candidate, reason)
    return counts
