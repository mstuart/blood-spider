"""Compare wire bytes and process outcomes across sent sequences and saved snapshot versions."""

import hashlib
import json
import random
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

if not __debug__:
    raise SystemExit("Run without -O so comparisons remain enabled")
if len(sys.argv) != 3:
    raise SystemExit("Usage: differential.py PREVIOUS CURRENT")
old, new = [Path(arg).resolve(strict=True) for arg in sys.argv[1:]]
rng = random.Random(12345)
variants = [
    "<b class=price data-qa=item>15</b>",
    "<span data-qa=item>16</span>",
    "<b class=price data-qa=item></b>",
    "<b class=price data-qa=item>bad</b>",
    "<b class=price data-qa=item>17</b><b class=price data-qa=item>33</b>",
    "<b hidden class=price data-qa=item>17</b>",
    "<div><b data-qa=item>90</b></div>",
    "<b class=price>18</b><b data-qa=item>20</b>",
    "<em>none</em>",
    "<b class=price data-qa=item>99999999999999999999999</b>",
    "<b class=price data-qa=wrong>15</b>",
    "<b class=price data-qa=item><i>9</i></b>",
    "<b class=price data-qa=item>15</b><b data-qa=item>9</b>",
]


def row(k, i, note=""):
    return f'<section data-key="key{k}">{variants[i]}{note}</section>'


def command(binary, *args, data=b""):
    return subprocess.run(
        [binary, *args], cwd=root, input=data, capture_output=True, timeout=15
    )


def mark(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


stats = Counter()
sources = 0
with tempfile.TemporaryDirectory() as temp:
    root = Path(temp)
    for keyed, witness in [(False, False), (True, False), (True, True)]:
        source = [
            row(i, 0, "<small>Old</small>" if i % 2 else "")
            for i in range(7 if keyed else 1)
        ]
        fare = dict(name="fare", type="integer", css="b.price")
        if witness:
            fare["witness"] = "[data-qa=item]"
        fields = [fare, dict(name="note", css="small", required=False)]
        schema = dict(rows="section", fields=fields)
        if keyed:
            fields.insert(1, dict(name="id", css=":scope", attr="data-key"))
            schema["key"] = "id"
        (root / "schema").write_text(json.dumps(schema))
        (root / "source").write_text("".join(source))
        record = command(
            old, "record", "source", "--schema", "schema", "--output", "saved"
        )
        assert record.returncode == 0, record.stderr
        pages = [
            "",
            "".join(source),
            "".join(reversed(source)),
            source[-1],
            source[0] * 2,
            source[0].replace("key0", "x" * 513),
        ]
        for i in range(128):
            keys = list(range(len(source)))
            if keyed:
                rng.shuffle(keys)
                if i % 5 == 1:
                    keys = keys[:3]
                if i % 5 == 2:
                    keys[0] = keys[1]
                if i % 5 == 3:
                    keys[0] = 123
            pages.append(
                "".join(
                    row(
                        k,
                        rng.randrange(len(variants)),
                        rng.choice(
                            ["", "<small>New</small>", "<small hidden>Old</small>"]
                        ),
                    )
                    for k in keys
                )
            )
        pages.append("".join(source))
        wire = b'["a"]\ninvalid\n' + b"".join(
            (json.dumps(p) + "\n").encode() for p in pages
        )
        original = json.loads((root / "saved").read_text())
        for version in [2, 1]:
            saved = {**original, "version": version}
            (root / "snapshot").write_text(json.dumps(saved))
            for args in [
                ("--schema", "schema"),
                ("--baseline", "snapshot"),
                *(
                    ("--baseline", "snapshot", "--recover-at", m)
                    for m in ("75", "88", "100")
                ),
            ]:
                a, b = [
                    command(exe, "batch", "extract", *args, data=wire)
                    for exe in (old, new)
                ]
                assert (
                    a.returncode == b.returncode == 1
                    and a.stdout == b.stdout
                    and a.stderr == b.stderr
                ), (args, version, a.returncode, b.returncode, a.stderr, b.stderr)
                replies = [json.loads(line) for line in b.stdout.splitlines()]
                assert len(replies) == len(pages) + 2 and replies[-1]["ok"]
                for page in replies:
                    stats["frames"] += 1
                    if "error" in page:
                        stats[page["error"]] += 1
                    else:
                        stats.update(row["status"]["fare"] for row in page["rows"])
                sources += 1
print(
    json.dumps(
        dict(reference=mark(old), candidate=mark(new), streams=sources, checks=stats),
        indent=2,
    )
)
