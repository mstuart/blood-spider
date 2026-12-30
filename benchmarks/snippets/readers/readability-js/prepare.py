"""Recreate the 1,018 local UTF-8 files with the release benchmark's decoder."""
import argparse
from pathlib import Path
import sys

from trafilatura.utils import decode_file


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("spider", type=Path, help="Blood Spider 0.5.0 source tree")
parser.add_argument("corpus", type=Path, help="pinned Trafilatura Git checkout")
parser.add_argument("destination", type=Path, help="directory for numbered files")
args = parser.parse_args()
sys.dont_write_bytecode = True
sys.path.insert(0, str(args.spider.resolve() / "benchmarks" / "snippets"))
from run import corpus_pages

pages = corpus_pages(args.corpus.resolve())
if len(pages) != 1018:
    raise ValueError("Unexpected number of pages")
args.destination.mkdir(parents=True, exist_ok=True)
for index, (_, data) in enumerate(pages):
    (args.destination / f"{index}.html").write_bytes(decode_file(data).encode("utf-8"))
