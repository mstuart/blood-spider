"""Send the entire test set to one Spider process, including input encoding in the time."""
import json
import subprocess


def available(binary):
    return b"spider batch " in subprocess.check_output([binary, "--help"], timeout=10)


def run(binary, mode, pages):
    wire = "".join(json.dumps(page, ensure_ascii=False) + "\n" for page in pages.values())
    output = subprocess.check_output([binary, "batch", mode], input=wire.encode(), timeout=20)
    rows = [json.loads(line) for line in output.splitlines()]
    if len(rows) != len(pages) or not all(row["ok"] is True for row in rows):
        raise ValueError("Invalid batch output")
    return {key: row[mode] for key, row in zip(pages, rows, strict=True)}
