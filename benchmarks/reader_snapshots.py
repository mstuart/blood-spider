"""Pinned release replays for 181 articles, 1,018 snippet pages and 134 Readability pages."""

from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CURRENT = "layouts"
SNAPSHOTS = {
    "0.70": ("reader-0.15.0.json", "450128436334d13498d0c2977864f3bbdf86b65c5a2057bbc60094ac1bbbb40c"),
    CURRENT: ("reader_examples/release-layouts.json", "0023fa1aac42258833a740cd736776ace7828081e4ccf0ec50df0b261aa22dd7"),
    "boundaries": ("reader_examples/release.json", "8b6472ee90e1e27bb8e1ead45c56ba13f4bb9511ffa0e11cadbd9490ed4ed7fb"),
}


def snapshot(name=CURRENT):
    path, pin = SNAPSHOTS[name]
    raw = (ROOT / path).read_bytes()
    if sha256(raw).hexdigest() != pin:
        raise ValueError(f"changed reader snapshot: {path}")
    return json.loads(raw)


def verify_replay(replay, executable):
    """Accept a reviewed complete report from the exact executable being timed."""
    body = dict(replay)
    if body.pop("executable", None) != executable:
        raise ValueError("replay and timing binaries differ")
    if not any(body == snapshot(name) for name in SNAPSHOTS):
        raise ValueError("replay differs from the reviewed snapshots")
