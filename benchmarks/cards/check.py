"""Exercise card filtering with generated documents and a trusted local Spider build."""

import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


LEAD = (
    "An engineer will meet residents outside the old station at noon on Wednesday to discuss the "
    "new platform. During the first week the day trains will use the east track while workers "
    "measure the gaps between the steps and the doors on the west side of the station."
)
TAIL = (
    "Families traveling with bicycles can still use the crossing at the far end of the platform. "
    "The new crossing near the entrance will only open once the inspectors have checked the gates "
    "and tested the warning signals with a train approaching from both directions."
)
SUMMARY = "The local guide includes ferry schedules and maps for passengers arriving by train."


def card(name, label="Open map", *, repeats=2, description=SUMMARY):
    title = f"<p>{name}</p>" * repeats
    return f"<div>{title}<p>{description}</p><p>{label}</p></div>"


def check(binary, page, html, expected):
    page.write_text(html, encoding="utf-8")
    for plain in (False, True):
        command = [binary, "article", page]
        if plain:
            command.append("--text")
        job = subprocess.run(command, capture_output=True, timeout=30, check=True)
        body = job.stdout.decode().removesuffix("\n") if plain else json.loads(job.stdout)["text"]
        if body != "\n\n".join(expected):
            raise ValueError(f"expected {len(expected)} paragraphs, got {len(body.splitlines())} lines")


def main(binary):
    with TemporaryDirectory() as work:
        page = Path(work) / "page.html"
        names = ["North", "South", "West"]
        group = "".join(card(name) for name in names)
        lead, tail = f"<p>{LEAD}</p>", f"<p>{TAIL}</p>"
        for depth in (1, 256, 1000):
            for order in (group + lead + tail, lead + group + tail, lead + tail + group):
                check(binary, page, "<div>" * depth + order + "</div>" * depth, [LEAD, TAIL])
        # Repeated labels are common in genuine interviews and instructions.
        questions = "".join(card(name, repeats=1) for name in names)
        answers = [field for name in names for field in (name, SUMMARY, "Open map")]
        check(binary, page, "<main>" + lead + questions + tail + "</main>", [LEAD, *answers, TAIL])
        # A recurring section heading is not a card action.
        chapters = group.replace("<p>Open map</p>", "<h2>Open map</h2>")
        full = [field for name in names for field in (name, name, SUMMARY, "Open map")]
        check(binary, page, "<article>" + lead + chapters + tail + "</article>", [LEAD, *full, TAIL])
        # A collection alone must still yield its contents.
        check(binary, page, "<main>" + group + "</main>", full[2:])
        # Exercise the 20,000-passage limit including two independent paragraphs.
        cards = "".join(card(f"Stop {n}") for n in range(4999))
        check(binary, page, "<main>" + lead + cards + "<p>Inspection</p><p>Complete</p>" + tail + "</main>",
              [LEAD, "Inspection", "Complete", TAIL])
    print("Synthetic article and collection checks passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spider", type=Path)
    main(parser.parse_args().spider.resolve(strict=True))
