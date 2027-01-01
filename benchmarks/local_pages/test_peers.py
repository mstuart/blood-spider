"""Check the local adapters without installing extractors or running a binary."""

import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import peers

BINARY = Path("spider")
HTML = "<p>Le café</p>"


def reply(code, row):
    return subprocess.CompletedProcess([], code, json.dumps(row).encode() + b"\n", b"")


class PeerTests(unittest.TestCase):
    @patch("blood_spider._execute")
    def test_article_modes(self, execute):
        article = dict(text="Le café", blocks=1, title="", author="", canonical="", published="")
        execute.return_value = reply(0, dict(ok=True, article=article))
        for retry in (False, True):
            self.assertEqual(peers.read_spider(BINARY, HTML, "article", retry), ("Le café", "ok"))
            args, frame, timeout = execute.call_args.args
            self.assertEqual(args, [str(BINARY.resolve()), "batch", "article"] +
                             (["--resolve-streams"] if retry else []))
            self.assertEqual(json.loads(frame), HTML)
            self.assertEqual(timeout, 30)
        peers.read_spider(BINARY, "é" * (1024**2 + 1), "article", True)
        self.assertEqual(execute.call_args.args[0][-2:], ["--resolve-streams", "--large-file"])

    @patch("blood_spider._execute")
    def test_mixed_readers_share_markdown_conversion(self, execute):
        markdown = "# Le café"
        execute.return_value = reply(0, dict(ok=True, markdown=markdown))
        peer = Mock()
        peer.extract.return_value = markdown
        with (patch.dict(sys.modules, trafilatura=peer), patch.object(peers, "engine", return_value="md"),
              patch.object(peers, "plain", return_value="Le café") as plain):
            self.assertEqual(peers.read_spider(BINARY, HTML, "mixed", True), ("Le café", "ok"))
            self.assertEqual(execute.call_args.args[0][1:], ["batch", "markdown", "--focus", "--large-file"])
            self.assertEqual(peers.read_trafilatura(HTML, "mixed"), ("Le café", "ok"))
            peer.extract.assert_called_once_with(HTML, output_format="markdown", include_comments=False)
            self.assertEqual(plain.call_count, 2)
            plain.assert_called_with(markdown, "md")

    @patch("blood_spider._execute")
    def test_empty_and_invalid_replies(self, execute):
        execute.return_value = reply(1, dict(ok=False, markdown=""))
        self.assertEqual(peers.read_spider(BINARY, HTML, "mixed", False), ("", "empty"))
        execute.side_effect = [reply(1, dict(ok=False, error="rejected")),
                               reply(0, dict(ok=True, markdown="")),
                               reply(0, dict(ok=False, markdown="")),
                               subprocess.TimeoutExpired("spider", 30)]
        for _ in range(4):
            self.assertEqual(peers.read_spider(BINARY, HTML, "mixed", False), ("", "error"))

    def test_peer_article(self):
        peer = Mock()
        peer.extract.side_effect = ["Le café", None, ValueError("failed")]
        with patch.dict(sys.modules, trafilatura=peer):
            self.assertEqual(peers.read_trafilatura(HTML, "article"), ("Le café", "ok"))
            peer.extract.assert_called_once_with(HTML, output_format="txt", include_comments=False)
            self.assertEqual(peers.read_trafilatura(HTML, "article"), ("", "empty"))
            self.assertEqual(peers.read_trafilatura(HTML, "article"), ("", "error"))


if __name__ == "__main__":
    unittest.main()
