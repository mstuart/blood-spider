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

    @patch("peers.Spider")
    def test_persistent_workers(self, client):
        small, large, mixed = Mock(), Mock(), Mock()
        small.article.return_value.text = "short"
        large.article.return_value.text = "long"
        mixed.markdown.return_value = ""
        client.return_value.article_session.side_effect = [small, large]
        client.return_value.markdown_session.return_value = mixed
        with peers.persistent_spider(BINARY) as read:
            self.assertFalse(client.return_value.article_session.called)
            self.assertEqual(read(BINARY, HTML, "article", True), ("short", "ok"))
            self.assertEqual(read(BINARY, HTML, "mixed", False), ("", "empty"))
            self.assertEqual(read(BINARY, "é" * (1024**2 + 1), "article", True), ("long", "ok"))
            self.assertEqual(read(BINARY, HTML, "article", True), ("short", "ok"))
        options = [call.kwargs for call in client.return_value.article_session.call_args_list]
        self.assertEqual(options, [dict(resolve_streams=True, large_file=large) for large in (False, True)])
        client.return_value.markdown_session.assert_called_once_with(focus=True, large_file=True)
        for worker in (small, large, mixed):
            worker.close.assert_called_once_with()

    @patch("peers.Spider")
    def test_recover_on_next_page_only_after_transport_failure(self, client):
        first, second = Mock(), Mock()
        rejected = peers.SpiderError("rejected")
        rejected.page_error = "invalid"
        first.article.side_effect = [rejected, Mock(text="still aligned"), peers.SpiderError("bad frame")]
        second.article.return_value.text = "new worker"
        client.return_value.article_session.side_effect = [first, second]
        with peers.persistent_spider(BINARY) as read:
            results = [read(BINARY, HTML, "article", False) for _ in range(4)]
        self.assertEqual(results, [("", "error"), ("still aligned", "ok"),
                                   ("", "error"), ("new worker", "ok")])
        second.close.assert_called_once_with()

    @patch("peers.Spider")
    def test_shutdown_checks_every_worker(self, client):
        article, mixed = client.return_value.article_session.return_value, client.return_value.markdown_session.return_value
        mixed.close.side_effect = peers.SpiderError("bad final exit")
        with self.assertRaisesRegex(ValueError, "shutdown"), peers.persistent_spider(BINARY) as read:
            read(BINARY, HTML, "article", False)
            read(BINARY, HTML, "mixed", False)
        article.close.assert_called_once_with()
        mixed.close.assert_called_once_with()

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
