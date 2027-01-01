"""Exercise the technical screen against synthetic history, without corpus files."""

import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from technical import overlap as screen

ispras = screen.ispras


def span(text, start=0, end=1):
    return {"globalOffsets": {"start": start, "end": end}, "hypertextlabels": ["text"], "text": text}


def page(url="https://history.example.org/plain", html="<p>unrelated</p>", labels=()):
    return {"url": url, "html": html, "labels": list(labels)}


class Prior(unittest.TestCase):
    def setUp(self):
        self.matches = ispras.news.Overlap()
        self.args = SimpleNamespace(ispras=Path("synthetic-ispras.json"))
        self.earlier = self.enterContext(patch.object(ispras, "prior"))

    def candidate(self, key, host="candidate.net", text="", raw=None, path=None):
        site = ispras.old.audit.site(host)
        self.matches.add(key, site, key, raw if raw is not None else key.encode(), ispras.tokens(text))
        if path:
            self.matches.indexes["url"][(host, path)].add(key)

    def audit(self, *records):
        # Preserve the real source/schema checks with a synthetic in-memory pin.
        data = [page()] * (722 - len(records)) + list(records)
        raw = json.dumps(data, ensure_ascii=False).encode()
        source = Mock()
        source.stat.return_value.st_size = len(raw)
        source.read_bytes.return_value = raw
        self.args.ispras = source
        with patch.multiple(ispras, PIN=ispras.digest(raw), SIZE=len(raw)):
            counts = screen.prior(self.matches, self.args)
        self.earlier.assert_called_once_with(self.matches, self.args)
        source.read_bytes.assert_called_once_with()
        self.assertEqual(counts, {**ispras.PRIOR, "ispras": 722})
        self.assertEqual(sum(counts.values()), 15_030)
        self.assertIsNot(counts, screen.PRIOR)
        self.matches.propagate()
        return self.matches.excluded

    def test_rejected_pages_still_supply_all_available_evidence(self):
        self.candidate("url", "example.com", path="/a b")
        self.candidate("reference", text="Первый второй")
        self.candidate("sibling", "sub.candidate.net")
        self.candidate("empty", "empty.net", raw=b"")
        self.candidate("exact", "other.net", raw=b"<p>other</p>")
        reasons = self.audit(
            page("https://www.example.com/A%20B/?source=test", "", [span("второй", 5, 7), span("Первый")]),
            page(html="<p>other</p>"),
        )
        self.assertTrue({"prior url", "prior site"} <= reasons["url"])
        self.assertIn("prior reference", reasons["reference"])
        self.assertEqual(reasons["sibling"], {"prior overlap on same site"})
        self.assertIn("prior html", reasons["empty"])
        self.assertIn("prior html", reasons["exact"])

    def test_declared_sites_and_visible_phrases_survive_invalid_labels(self):
        words = " ".join(f"word{i}" for i in range(48))
        self.candidate("body", text=words)
        self.candidate("invalid", "invalid.net", text="invalid span")
        self.candidate("script", "script.net", text="hidden script")
        self.candidate("canonical", "source.net", path="/story")
        self.candidate("og", "other.com")
        raw = (
            '<link rel="canonical" href="https://source.net/story">'
            '<meta property="og:url" content="https://blog.other.com/post">'
            f"<script>hidden script</script><article>prefix {words} suffix</article>"
        )
        reasons = self.audit(page(html=raw, labels=[span("invalid span", 4, 1)]))
        self.assertEqual(reasons["body"], {"prior phrases"})
        self.assertIn("prior url", reasons["canonical"])
        self.assertIn("prior site", reasons["og"])
        self.assertFalse(reasons["invalid"] or reasons["script"])

    def test_additional_development_site_covers_subdomains_only(self):
        self.candidate("rust", "doc.rust-lang.org")
        self.candidate("other", "rust-lang.org.example.net")
        reasons = self.audit()
        self.assertEqual(reasons["rust"], {"prior Rust documentation title benchmark"})
        self.assertFalse(reasons["other"])

    def test_truncated_extra_duplicate_and_changed_history_fail_closed(self):
        rows = [(str(i), page()) for i in range(722)]
        for bad in [rows[:-1], rows + [("extra", page())], rows[:-1] + rows[:1]]:
            with patch.object(ispras, "source", return_value=bad), self.assertRaises(ValueError):
                screen.prior(self.matches, self.args)
        with (
            patch.object(ispras, "source", return_value=rows),
            patch.dict(ispras.PRIOR, earlier=1332),
            patch.dict(screen.PRIOR, earlier=1332),
            self.assertRaisesRegex(ValueError, "incomplete prior"),
        ):
            screen.prior(self.matches, self.args)

    def test_bad_source_pin_and_earlier_failure_abort(self):
        path = Mock()
        path.stat.return_value.st_size = ispras.SIZE
        path.read_bytes.return_value = b"[]"
        self.args.ispras = path
        with self.assertRaisesRegex(ValueError, "source digest"):
            screen.prior(self.matches, self.args)
        self.earlier.side_effect = ValueError("earlier inventory changed")
        with self.assertRaisesRegex(ValueError, "earlier inventory"):
            screen.prior(self.matches, self.args)
        path.read_bytes.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
