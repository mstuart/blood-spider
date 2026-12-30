"""Two rail departures per page. Freeze this file before evaluating either build."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

TRIP = "N-9"
CONTROL = "S-3"
OLD = '<p>Previous platform <b class="previous">18</b></p>'
WITNESS = '[data-role="platform"]'
BAY = '<p>Platform <b class="bay" data-role="platform">{}</b></p>'
BASE = BAY.format(7) + OLD
CASES = [
    ("new-wrapper", 9, '<section><p>Platform <span class="bay" data-role="platform">9</span></p></section>' + OLD),
    ("added-id", 5, '<p>Platform <b class="bay" id="platform" data-role="platform">5</b></p>'),
    ("new-class", 12, '<p>Platform <b class="assigned" data-role="platform">12</b></p>' + OLD),
    ("new-control", 2, '<p>Platform <em data-role="platform">2</em></p>'),
    ("adjacent-value", 8, '<p>Car <b>4</b></p><p>Platform <b>8</b></p>' + OLD),
    ("punctuation", 14, '<p>Platform: <b class="bay" data-role="platform">14</b></p>'),
    ("swapped-labels", 11, '<p>Previous platform <b class="bay" data-role="platform">7</b></p><p>Platform <b class="previous">11</b></p>'),
    ("connection", 3, '<aside>Connection <b class="bay" data-role="platform">5</b></aside><p>Platform <b>3</b></p>'),
    ("removed", 4, '<del>' + BAY.format(7) + '</del><p>Platform <b data-role="platform">4</b></p>'),
    ("reused", 19, '<p>Previous platform <b class="bay">7</b></p><p>Platform <b class="new" data-role="platform">19</b></p>'),
    ("hidden", 6, '<section hidden>' + BAY.format(7) + '</section><p>Platform <b data-role="platform">6</b></p>'),
    ("two-markers", 13, '<p>Previous platform <b data-role="platform">7</b></p>' + BAY.format(13)),
    ("cancelled", None, "<p>Cancelled</p>"),
    ("conflicting", None, BAY.format(1) + BAY.format(2)),
    ("previous-only", None, '<p>Previous platform <b class="bay" data-role="platform">7</b></p>'),
    ("empty", None, BAY.format("")),
    ("invalid", None, BAY.format("TBA")),
    ("mixed", None, BAY.format("2 or <em>3</em>")),
]


def card(trip, name, body):
    return f'<article data-trip="{trip}"><h1>{name}</h1>{body}</article>'


def run(binary, work, *args):
    p = subprocess.run([binary, *args], cwd=work, capture_output=True, text=True, timeout=15)
    if p.returncode not in (0, 1):
        raise RuntimeError(p.stderr)
    return p


def measure(binary, witness, work):
    platform = dict(name="platform", css=".bay", type="integer")
    if witness:
        platform["witness"] = WITNESS
    spec = dict(rows="article", key="trip", fields=[
        dict(name="trip", css=":scope", attr="data-trip"), dict(name="destination", css="h1"), platform])
    (work / "schema.json").write_text(json.dumps(spec))
    page = work / "board.html"
    page.write_text(card(TRIP, "North", BASE) + card(CONTROL, "South", BAY.format(10)))
    assert run(binary, work, "record", "board.html", "--schema", "schema.json", "--output", "ref.json").returncode == 0
    for mode in ((), ("--recover-at", "75")):
        totals = Counter()
        outcomes = []
        for index, (case, expected, body) in enumerate(CASES):
            control = 25 + index
            page.write_text(card(CONTROL, "South", BAY.format(control)) + card(TRIP, "North", body))
            result = run(binary, work, "extract", "board.html", "--baseline", "ref.json", *mode)
            rows = json.loads(result.stdout)
            assert len(rows) == 2 and {row["key"] for row in rows} == {TRIP, CONTROL}
            fields = {row["key"]: row["data"] for row in rows}
            assert fields[CONTROL]["platform"] == control and fields[CONTROL]["destination"] == "South"
            assert fields[TRIP]["destination"] == "North"
            value = fields[TRIP]["platform"]
            if value is None:
                outcome = "rejected" if expected is None else "withheld"
            else:
                outcome = "correct" if type(value) is int and expected == value else "wrong"
            outcomes.append([case, expected, value, outcome])
            totals[outcome] += 1
        yield dict(witness=witness, threshold=75 if mode else None, controls=len(CASES),
                   counts={k: totals[k] for k in ("correct", "wrong", "withheld", "rejected")}, cases=outcomes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binaries", nargs="+", type=Path)
    args = parser.parse_args()
    data = {"fixture_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), "runs": {}}
    for path in args.binaries:
        binary = path.resolve(strict=True)
        version = subprocess.check_output([binary, "--version"], text=True).strip()
        assert version not in data["runs"]
        with tempfile.TemporaryDirectory() as tmp:
            data["runs"][version] = [r for w in (False, True) for r in measure(binary, w, Path(tmp))]
    print(json.dumps(data, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
