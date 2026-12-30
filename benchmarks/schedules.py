"""Offline holdout for a conference's advertised talk start time.

Run python3 benchmarks/schedules.py ./spider [path/to/another/spider ...].
Each CLI records its own copy of the same baseline. Every test page has one
talk, with a valid updated start. Count the exported datetime, including
silent mistakes when the original selector still matches.
"""

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import subprocess
import tempfile


SCHEMA = {
    "rows": "article",
    "key": "talk",
    "fields": [
        {"name": "talk", "css": ":scope", "attr": "data-talk"},
        {"name": "start", "css": ".session-start", "attr": "datetime"},
    ],
}

BASELINE = (
    '<div class="slot">Starts <time class="session-start" itemprop="startDate" '
    'datetime="10:00">10:00</time></div>'
    '<div class="slot">Ends <time class="session-end" itemprop="endDate" '
    'datetime="11:00">11:00</time></div>'
)

# {start} is the announced new time. The old 10:00 slot can be reused.
# Keep the answers independent of whether any particular selector survives.
CASES = [
    ("rescheduled", "11:30", BASELINE.replace("10:00", "{start}").replace("11:00", "12:30")),
    ("extra-wrapper", "13:30",
     '<section><div class="slot">Starts <time class="session-start" itemprop="startDate" '
     'datetime="{start}">1:30 pm</time></div></section>'),
    ("new-class", "12:15",
     '<div class="slot">Starts <time class="begins" itemprop="startDate" '
     'datetime="{start}">12:15</time></div>'),
    ("new-grid", "09:45",
     '<dl><dt>Talk begins</dt><dd><time itemprop="startDate" datetime="{start}">9:45 am</time></dd>'
     '<dt>Ends</dt><dd><time itemprop="endDate" datetime="10:45">10:45 am</time></dd></dl>'),
    ("class-on-parent", "14:00",
     '<p class="session-start">Starts at <time itemprop="startDate" datetime="{start}">14:00</time></p>'),
    ("end-first", "11:15",
     '<div class="slot">Ends <time class="session-end" itemprop="endDate" datetime="12:15">12:15</time></div>'
     '<div class="slot">Starts <time class="begin" itemprop="startDate" datetime="{start}">11:15</time></div>'),
    ("plain-range", "15:10",
     '<p>Session <time datetime="{start}">15:10</time> to <time datetime="16:10">16:10</time></p>'),
    ("doors-first", "10:30",
     '<div class="slot">Doors <time datetime="10:00">10:00</time></div>'
     '<div class="slot">Starts <time datetime="{start}">10:30</time></div>'),
    ("old-start-struck", "11:00",
     '<div class="slot">Starts <del><time class="session-start" datetime="10:00">10:00</time></del>'
     '<ins><time itemprop="startDate" datetime="{start}">11:00</time></ins></div>'),
    ("mobile-copy", "09:00",
     '<div class="desktop">Starts <time class="session-start" datetime="{start}">09:00</time></div>'
     '<div class="mobile"><time class="session-start" datetime="{start}">9 am</time></div>'),
    ("hidden-old-card", "14:45",
     '<div hidden class="slot">Starts <time class="session-start" itemprop="startDate" '
     'datetime="10:00">10:00</time></div>'
     '<div class="slot">Starts <time itemprop="startDate" datetime="{start}">14:45</time></div>'),
    ("class-now-end", "09:20",
     '<div class="slot">Ends <time class="session-start" itemprop="endDate" datetime="10:20">10:20</time></div>'
     '<div class="slot">Starts <time itemprop="startDate" datetime="{start}">09:20</time></div>'),
    ("doors-use-old-class", "10:15",
     '<div class="slot">Doors <time class="session-start" datetime="10:00">10:00</time></div>'
     '<div class="slot">Starts <time class="talk" itemprop="startDate" datetime="{start}">10:15</time></div>'),
    ("related-session", "16:00",
     '<aside><h3>Related talk: Ocean maps</h3><div class="slot">Starts '
     '<time class="session-start" itemprop="startDate" datetime="10:00">10:00</time></div></aside>'
     '<div class="slot">Starts <time itemprop="startDate" datetime="{start}">16:00</time></div>'),
    ("stale-microdata", "12:00",
     '<div class="slot">Registration opens <time class="session-start" itemprop="startDate" '
     'datetime="10:00">10:00</time></div><p>Talk starts <time datetime="{start}">12:00</time></p>'),
    ("previous-day", "10:40",
     '<p>Rehearsal <time datetime="2026-10-08T10:40">Thursday 10:40</time></p>'
     '<p>Talk <time datetime="{start}">Friday 10:40</time></p>'),
]


def page(body):
    # Expand clock-only times to the event date. Preserve the dated rehearsal.
    body = re.sub(r'datetime="(?=\d\d:)', 'datetime="2026-10-09T', body)
    return ('<!doctype html><html><body><article data-talk="atlas">'
            '<h2>Mapping the night sky</h2>' + body + '</article></body></html>')


def evaluate(binary, directory):
    html = directory / "schedule.html"
    schema = directory / "schema.json"
    snapshot = directory / "baseline.json"
    schema.write_text(json.dumps(SCHEMA), encoding="utf-8")
    html.write_text(page(BASELINE), encoding="utf-8")
    subprocess.run([binary, "record", html, "--schema", schema, "--output", snapshot],
                   check=True, stdout=subprocess.DEVNULL)
    counts = Counter()
    print(binary)
    for name, expected, body in CASES:
        html.write_text(page(body.format(start=expected)), encoding="utf-8")
        result = subprocess.run(
            [binary, "extract", html, "--baseline", snapshot, "--recover-at", "75"],
            capture_output=True, text=True, timeout=15,
        )
        if result.returncode not in (0, 1):
            raise RuntimeError(f"{name} failed with {result.returncode}: {result.stderr}")
        row, = json.loads(result.stdout)
        if row["data"]["talk"] != "atlas":
            raise ValueError(f"{name} lost talk identity")
        actual = row["data"]["start"]
        expected = "2026-10-09T" + expected
        if actual is None:
            outcome = "withheld"
        elif actual == expected:
            outcome = "correct"
        else:
            outcome = "wrong"
        counts[outcome] += 1
        print(f"{name:22} expected={expected} actual={str(actual):16} {outcome}")
    print(" ".join(f"{key}={counts[key]}" for key in ("correct", "withheld", "wrong")))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binaries", nargs="+")
    for executable in parser.parse_args().binaries:
        with tempfile.TemporaryDirectory() as temp:
            evaluate(executable, Path(temp))
