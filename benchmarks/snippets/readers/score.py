"""Score local Readability extractions using the release benchmark's exact labels."""
from pathlib import Path
import sys
import json
import argparse
from hashlib import sha256

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
import run
from trafilatura.utils import normalize_unicode, remove_control_characters

def score(labels, dev, source, issues):
    texts = json.loads(source.read_bytes())
    if len(texts) != len(labels) or not all(isinstance(item, str) for item in texts):
        raise ValueError(f"expected one string per page in {source}")
    normalized = [normalize_unicode(remove_control_characters(text)) for text in texts]
    rows = [run.count(item, text) for item, text in zip(labels, normalized, strict=True)]
    status = ["ok" if text.strip() else "empty" for text in normalized]
    flags = json.loads(issues.read_bytes())
    errors = {int(n) for n in flags.get("errors",flags.get("failures", []))}
    for n in errors:
        assert not texts[n].strip()
        status[n] = "error"
    assert {i for i,t in enumerate(texts) if not t.strip()} == set(flags["empty"])
    entry = dict(rows=rows, status=status, output_sha256=run.digest(texts))
    entry["scores"] = {"all": run.summarize(rows,status), **run.splits(entry,dev)}
    return entry

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corpus", type=Path)
    parser.add_argument("--go", type=Path)
    parser.add_argument("--js", type=Path)
    parser.add_argument("--js-issues", type=Path)
    parser.add_argument("--go-issues", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args=parser.parse_args()
    reference=json.loads(run.REVIEWED.read_bytes())
    dev=set(reference["dev_indices"])
    pages=run.corpus_pages(args.corpus)
    labels=[item for item,_ in pages]
    readers = dict(reference["live"])
    for name,source in {"Go Readability":args.go,"Mozilla Readability":args.js}.items():
        if source:
            readers[name] = score(labels,dev,source,args.go_issues if name.startswith("Go") else args.js_issues)
    comparisons={}
    for name,entry in readers.items():
        if name != run.ARTICLE:
            comparisons[name] = run.paired_interval({run.ARTICLE:readers[run.ARTICLE],run.TRAFILATURA:entry})
        print(name,entry["scores"]["all"])
    result = dict(reference_sha256=sha256(run.REVIEWED.read_bytes()).hexdigest(),
                  corpus_sha256=run.CORPUS_SHA,columns=run.COLUMNS,
                  scores={name:r["scores"] for name,r in readers.items()},
                  comparisons=comparisons,
                  extra_readers={k:v for k,v in readers.items() if k not in reference["live"]})
    args.output.write_text(json.dumps(result,ensure_ascii=False,sort_keys=True)+"\n")

if __name__ == "__main__":
    main()
