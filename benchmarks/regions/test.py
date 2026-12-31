"""Run with the pinned audit environment. No corpora or reader executables needed."""

import gzip
import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import screen


def page(prefix="sample", host="www.example.com"):
    paragraph = " ".join(f"{prefix}{n}" for n in range(48))
    return {
        "track_id": prefix,
        "url": f"https://{host}/{prefix}",
        "html": f'<html><body><nav>Menu</nav><p cc-select="true">{paragraph}</p></body></html>',
        "main_html": f"<p>{paragraph}</p>",
        "meta": {"language": "en", "style": "Content Listing", "level": "hard"},
    }


class Audit(unittest.TestCase):
    def setUp(self):
        self.matches = screen.news.Overlap()

    def test_no_selection_hints(self):
        source = (
            '<style id="cc-extraStyle">.mark-selected {color: red}</style>'
            '<p class="content MARK-selected" data-anno-uid="213" cc-select="true">'
            "<marked-text>Co</marked-text>ast <em>to</em><marked-tail> coast</marked-tail>.</p>"
            '<p class="mark-selected" cc-unloaded="true">End</p>'
        )
        clean = screen.scrub(screen.parse(source))
        self.assertEqual(
            clean,
            '<html><head></head><body><p class="content">Coast <em>to</em> coast.</p><p>End</p></body></html>',
        )
        self.assertEqual(screen.gold(source), ["coast", "to", "coast", "end"])

    def test_only_body_text_in_pruned_html(self):
        source = (
            "<html><head><title>Menu</title></head><body>"
            "<script>skip()</script><style>h1{}</style><noscript>skip</noscript>"
            '<template>skip</template><a href="/ignore">Cafe&#769;</a><div>文字</div></body></html>'
        )
        self.assertEqual(screen.gold(source), ["café", "文", "字"])
        row = page()
        row.update(groundtruth_content="unrelated", convert_main_content="other")
        entry = screen.candidate(self.matches, "sample", row)
        self.assertEqual(entry[5:], [48, "en", "Content Listing", "hard"])
        self.assertFalse(self.matches.excluded["sample"])

    def test_missing_short_unrelated_and_reordered(self):
        for value, reason in [
            ("", "short or missing region"),
            (None, "short or missing region"),
            ("<p>Short</p>", "short or missing region"),
            (page("other")["main_html"], "low source support"),
            (" ".join(reversed(screen.gold(page()["main_html"]))), "low source support"),
        ]:
            matches = screen.news.Overlap()
            screen.candidate(matches, "x", {**page(), "main_html": value})
            self.assertIn(reason, matches.excluded["x"])

    def test_residual_annotation_and_conflicting_site(self):
        row = page()
        row["html"] = (
            row["html"]
            .replace("<html>", '<html><head><link rel="canonical" href="https://example.org/x"></head>')
            .replace("Menu", "cc-select")
        )
        screen.candidate(self.matches, "x", row)
        self.assertEqual(self.matches.excluded["x"], {"residual annotation", "missing or conflicting site"})

    def test_prior_copy_on_other_domain_blocks_site(self):
        for key, host in (("a", "one.example.org"), ("b", "two.example.org"), ("c", "example.net")):
            screen.candidate(self.matches, key, page(key, host))
        words = screen.gold(page("a")["main_html"])
        self.matches.previous({"example.edu"}, b"unrelated", "", ["outside", *words[:36]])
        self.matches.propagate()
        self.assertIn("prior phrases", self.matches.excluded["a"])
        self.assertIn("prior overlap on same site", self.matches.excluded["b"])
        self.assertFalse(self.matches.excluded["c"])

    def test_internal_copies_and_normalized_addresses(self):
        a = page("a")
        b = {**a, "url": "http://example.com/A/?tracking=1", "html": a["html"].replace("true", "false")}
        c = page("c")
        rows = [("a", a), ("b", b), ("c", c)]
        for key, item in rows:
            screen.candidate(self.matches, key, item)
        with patch.object(screen, "pages", return_value=rows):
            screen.crosscheck(self.matches, None)
        for key in ("a", "b"):
            self.assertTrue(
                {"internal clean", "internal url", "internal reference"} <= self.matches.excluded[key]
            )
        self.assertFalse(self.matches.excluded["c"])

    def test_fixed_source_stream(self):
        raw = b"".join(json.dumps(item).encode() + b"\n" for item in [page("x"), page("y")])
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample"
            with patch.multiple(screen, SIZE=len(raw), PIN=screen.digest(raw), COUNT=2):
                for data in (raw, gzip.compress(raw)):
                    path.write_bytes(data)
                    self.assertEqual(
                        [k for k, _ in screen.pages(path)], [screen.digest("x"), screen.digest("y")]
                    )
                path.write_bytes(raw[:-1] + b" ")
                with self.assertRaisesRegex(ValueError, "digest"):
                    next(screen.pages(path))
            repeated = (json.dumps(page()).encode() + b"\n") * 2
            path.write_bytes(repeated)
            with (
                patch.multiple(screen, SIZE=len(repeated), PIN=screen.digest(repeated), COUNT=2),
                self.assertRaisesRegex(ValueError, "duplicate ID"),
            ):
                list(screen.pages(path))


if __name__ == "__main__":
    unittest.main()
