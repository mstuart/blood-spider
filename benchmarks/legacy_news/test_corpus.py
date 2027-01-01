"""Exercise the offline loader with small synthetic archives only."""

import hashlib
import io
import sys
import tarfile
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import corpus


class Corpus(unittest.TestCase):
    def test_text_nodes(self):
        self.assertEqual(corpus.reference(b"""
            <head><title>ignored</title><script>ignored</script></head>
            <body>unmarked<span class="x-nc-sel20">ignored</span>
            <SPAN class="a x-nc-sel2 b">  first &amp; <a>second</a>
              <span class="x-nc-sel2">third</span>
              <em class="x-nc-invisible">ignored</em>fourth
              <script>ignored</script><style>ignored</style>
              <template>ignored</template><!--ignored-->last
            </SPAN> outside
            <div class="x-nc-invisible"><span class="x-nc-sel2">hidden</span></div>
            <span class="x-nc-sel2">next</span>
        """), "first & second third fourth last next")

    def test_excluded_labels(self):
        for label in (0, 1, 3, 4, 5):
            with self.subTest(label=label):
                excluded = f'<span class="x-nc-sel{label}">ignored</span>'
                self.assertEqual(corpus.reference(excluded.encode()), "")
                nested = f'<span class="x-nc-sel2">before{excluded}after</span>'
                self.assertEqual(corpus.reference(nested.encode()), "before after")
        self.assertEqual(corpus.reference(b""), "")

    def test_decode(self):
        text = '<meta charset="iso-8859-1">café’s\r\n'
        for encoding in ("utf-8", "utf-8-sig", "utf-16", "utf-32", "cp1252"):
            with self.subTest(encoding=encoding):
                self.assertEqual(corpus.decode(text.encode(encoding)), text)
        legacy = '<meta content="text/html; charset=windows-1251">тест'
        self.assertEqual(corpus.decode(legacy.encode("cp1251")), legacy)
        self.assertEqual(corpus.decode(b"<meta charset=unknown>\x80\x81"), "<meta charset=unknown>€�")

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "fixture.tar.xz"
        self.source = b"<meta charset=iso-8859-1>\r\n\x93raw\x94"
        self.mapping = b"<urn:uuid:b>\thttps://b.invalid/\n<urn:uuid:a>\thttps://a.invalid/\n"
        self.files = [
            ("original/a.html", b"input"),
            ("annotated/b.html", '<span class="x-nc-sel2">café</span>'.encode()),
            ("annotated/a.html", b"unmarked"),
            ("original/b.html", self.source),
            (corpus.MAPPING, self.mapping),
        ]

    def load(self, files, wrong_digest=False):
        with tarfile.open(self.path, mode="w:xz") as archive:
            for name, data in files:
                member = tarfile.TarInfo(corpus.ROOT + name)
                member.size = len(data)
                archive.addfile(member, io.BytesIO(data))
        pin = hashlib.sha256(self.path.read_bytes()).hexdigest()
        with patch.multiple(corpus, COUNT=2, PIN="" if wrong_digest else pin):
            return list(corpus.pages(self.path))

    def test_pairing(self):
        first, second = self.load(self.files)
        self.assertEqual(first, (
            hashlib.sha256(b"l3s-gn1/0").hexdigest(), "https://b.invalid/", self.source,
            '<meta charset=iso-8859-1>\r\n“raw”', "café",
        ))
        self.assertEqual(second[1:], ("https://a.invalid/", b"input", "input", ""))
        self.assertNotEqual(first[0], second[0])
        self.assertEqual(self.load(reversed(self.files)), [first, second])
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_reject_unpaired_and_duplicate_members(self):
        with self.assertRaisesRegex(ValueError, "digest"):
            self.load(self.files, wrong_digest=True)
        for files in (
            self.files[1:], self.files[:-1], self.files + [self.files[0]],
            self.files + [("annotated/f.html", b"extra")],
            self.files[:-1] + [(corpus.MAPPING, self.mapping.replace(b"uuid:a", b"uuid:b"))],
        ):
            with self.assertRaises(ValueError) as problem:
                self.load(files)
            self.assertNotIn(".invalid", str(problem.exception))
            self.assertNotIn(".html", str(problem.exception))


if __name__ == "__main__":
    unittest.main()
