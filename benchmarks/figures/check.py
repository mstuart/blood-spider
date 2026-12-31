"""Check table and figure handling in local, generated article documents."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


def check(body, lines):
    path.write_text(body, encoding="utf-8")
    for plain in (True, False):
        command = [binary, "article", path]
        if plain:
            command.append("--text")
        data = subprocess.run(command, capture_output=True, timeout=20, check=True).stdout
        if plain:
            text = data.decode().removesuffix("\n")
        else:
            result = json.loads(data)
            if result["blocks"] != len(lines):
                raise ValueError("unexpected block count")
            text = result["text"]
        if text != "\n\n".join(lines):
            raise ValueError("figure or neighboring text changed")


binary = Path(sys.argv[1]).resolve(strict=True)
lead = "The island service will run every day after the first week of May."
tail = "Tickets are available on the morning of each crossing."
opening = f"<article><p>{lead}</p>"
closing = f"<p>{tail}</p></article>"
with TemporaryDirectory() as tmp:
    path = Path(tmp) / "crossings.html"
    for count in (2, 200):
        rows = "".join(f"<tr><td>Stop <em>{i}</em></td><td>{i+2}</td></tr>" for i in range(count))
        table = f"<table>{rows}</table>"
        caption = "<figcaption>The pier at night.</figcaption>"
        expected = [lead, *(f"Stop {i} {i+2}" for i in range(count)), tail]
        check(opening + table + closing, expected)
        for n in (0, 1018):
            check("<div>" * n + opening + f"<figure>{table}{caption}</figure>" +
                  closing + "</div>" * n, expected)
        for content in (table + table, table + "<img>", table + "Credit", "<div>" + table + "</div>",
                        f"<table role='presentation'>{rows}</table>", f"<table hidden>{rows}</table>"):
            check(opening + f"<figure>{content}</figure>" + closing, [lead, tail])
        for attrs in ("role='navigation'", "hidden", "aria-hidden='true'", "class='related'"):
            check(opening + f"<figure {attrs}>{table}</figure>" + closing, [lead, tail])
print("Figure, table and surrounding prose checks passed")
