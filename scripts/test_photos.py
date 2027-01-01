"""Run with python3 -IB scripts/test_photos.py /path/to/spider."""

from base64 import b64decode
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest


ROOT = Path(__file__).resolve().parents[1]
SPIDER = ROOT / "spider"
PNG = b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGNgmMkAAAE2AJrwJL1AAAAAAElFTkSuQmCC"
)


class Gallery(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.server.seen.append(self.path)
        if self.path == "/robots.txt":
            mime, body = "text/plain", b"User-agent: *\nAllow: /\n"
        elif self.path == "/moved.png":
            self.send_response(302)
            self.send_header("Location", "/logo.png")
            self.end_headers()
            return
        elif self.path == "/bad.png":
            mime, body = "image/png", b"this is not a PNG"
        elif self.path.endswith(".png"):
            mime, body = "image/png", PNG
        elif self.path in self.server.pages:
            mime, body = "text/html", self.server.pages[self.path].encode()
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class PhotosTest(unittest.TestCase):
    @classmethod
    def serve(cls, pages):
        server = HTTPServer(("127.0.0.1", 0), Gallery)
        server.seen = []
        server.pages = pages
        thread = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        cls.addClassCleanup(server.server_close)
        cls.addClassCleanup(thread.join)
        cls.addClassCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_port}", server.seen

    @classmethod
    def setUpClass(cls):
        # A second port lets us observe any cross-origin requests without leaving loopback.
        other, cls.external = cls.serve({})
        cls.origin, cls.seen = cls.serve({
            "/garden/": f"""
                <img src="/logo.png">
                <div class="mixed"><img src="fern.png"><img src="/bad.png"></div>
                <div class="redirect"><img src="/moved.png"></div>
                <figure class="plant"><img src="fern.png"></figure>
                <figure class="plant"><img src="{other}/outside.png"></figure>
                <a href="more/">More</a><a href="{other}/away">Elsewhere</a>""",
            "/garden/more/": """
                <figure class="plant"><img src="../fern.png"></figure>
                <figure class="plant"><img src="/rose.png"></figure>""",
        })
        cls.seed = cls.origin + "/garden/"

    def setUp(self):
        self.external.clear()
        self.seen.clear()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.output = Path(temp.name) / "photos"

    def invoke(self, *, save=False, css="figure.plant img", success=True, attempted=False):
        command = [sys.executable, "-IB", "examples/photos.py", self.seed,
                   "--css", css, "--depth", "1", "--limit", "5", "--spider", SPIDER]
        if save:
            command.extend(["--output", self.output])
        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=20)
        self.assertEqual(self.external, [])
        self.assertNotIn("/logo.png", self.seen)
        if not success:
            self.assertNotEqual(result.returncode, 0, result.stdout)
            if not attempted:
                self.assertFalse(any(path.endswith(".png") for path in self.seen))
            return
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual((report["references"], report["duplicates"], report["excluded"]), (4, 1, 1))
        self.assertCountEqual(
            [(photo["url"], photo["source"]) for photo in report["photos"]],
            [(self.seed + "fern.png", self.seed), (self.origin + "/rose.png", self.seed + "more/")],
        )
        return report

    def test_preview_does_not_fetch_images(self):
        report = self.invoke()
        self.assertFalse(any(path.endswith(".png") for path in self.seen))
        for photo in report["photos"]:
            self.assertNotIn("file", photo)

    def test_save_once_per_url(self):
        report = self.invoke(save=True)
        self.assertCountEqual([path for path in self.seen if path.endswith(".png")],
                              ["/garden/fern.png", "/rose.png"])
        manifest = self.output / "manifest.json"
        self.assertEqual(json.loads(manifest.read_text()), report)
        files = [self.output / photo["file"] for photo in report["photos"]]
        self.assertCountEqual(self.output.iterdir(), [manifest, *files])
        for path in files:
            self.assertEqual(path.read_bytes(), PNG)

    def test_redirect_stops_before_destination(self):
        self.invoke(save=True, css=".redirect img", success=False, attempted=True)
        self.assertIn("/moved.png", self.seen)
        self.assertFalse(self.output.exists())

    def test_bad_image_does_not_leave_partial_set(self):
        self.invoke(save=True, css=".mixed img", success=False, attempted=True)
        self.assertIn("/garden/fern.png", self.seen)
        self.assertIn("/bad.png", self.seen)
        self.assertFalse(self.output.exists())

    def test_existing_folder_is_preserved(self):
        self.output.mkdir()
        original = self.output / "manifest.json"
        original.write_text("keep")
        self.invoke(save=True, success=False)
        self.assertEqual(list(self.output.iterdir()), [original])
        self.assertEqual(original.read_text(), "keep")

    def test_empty_selection_leaves_no_folder(self):
        self.invoke(save=True, css="figure.missing img", success=False)
        self.assertIn("/garden/", self.seen)
        self.assertFalse(self.output.exists())


if __name__ == "__main__":
    if len(sys.argv) > 1:
        SPIDER = Path(sys.argv.pop(1)).resolve()
    unittest.main()
