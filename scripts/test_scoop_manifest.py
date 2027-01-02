"""Test Scoop packaging offline, including the published manifest's layout."""

import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
from package import VERSION
from scoop_manifest import manifest


class ScoopManifestTest(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.directory = Path(work.name)
        self.archive = self.directory / f"blood-spider-{VERSION}-windows-x86_64.zip"

    def test_release_and_bucket_layout(self):
        with zipfile.ZipFile(self.archive, "w") as package:
            package.writestr("spider.exe", b"test binary")
        release = manifest(self.directory)
        self.assertEqual(release["version"], VERSION)
        checksum = hashlib.sha256(self.archive.read_bytes()).hexdigest()
        self.assertEqual(release["architecture"]["64bit"]["hash"], checksum)

        # The bucket can still point at the last published version during a build.
        bucket = json.loads((SCRIPTS.parent / "bucket/blood-spider.json").read_text(encoding="utf-8"))
        for app in (release, bucket):
            version = app["version"]
            self.assertEqual(app["bin"], "spider.exe")
            self.assertEqual(set(app["architecture"]), {"64bit"})
            windows = app["architecture"]["64bit"]
            self.assertRegex(windows["hash"], r"^[a-f0-9]{64}$")
            self.assertEqual(
                windows["url"],
                f"https://github.com/mstuart/blood-spider/releases/download/v{version}/"
                f"blood-spider-{version}-windows-x86_64.zip",
            )

    def test_rejects_invalid_archives(self):
        with self.assertRaises(FileNotFoundError):
            manifest(self.directory)
        self.archive.write_bytes(b"broken")
        with self.assertRaises(zipfile.BadZipFile):
            manifest(self.directory)
        for name, content, error in (("nested/spider.exe", b"test", KeyError), ("spider.exe", b"", ValueError)):
            with self.subTest(name=name):
                with zipfile.ZipFile(self.archive, "w") as package:
                    package.writestr(name, content)
                with self.assertRaises(error):
                    manifest(self.directory)


if __name__ == "__main__":
    unittest.main()
