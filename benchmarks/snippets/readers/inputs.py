"""Prepare the pinned 1,018 multilingual pages. Does not execute site code."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from run import corpus_pages
from trafilatura.utils import decode_file

repo, output = map(Path, sys.argv[1:])
output.mkdir(exist_ok=True)
for i, (_, data) in enumerate(corpus_pages(repo)):
    (output / f"{i}.html").write_bytes(decode_file(data).encode())
print(f"Wrote {i+1} UTF-8 documents.")
