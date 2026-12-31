"""Compare startup-inclusive Python main Markdown calls on fixed offline HTML.

Each observation includes worker startup, decoding, unwrapping and shutdown.
Fixture generation, exact string comparisons and hashing are outside the timer.
Each row records [method, elapsed wall nanoseconds, output SHA-256] in run order.
Paired ratios divide session time by the other method's time in the same round.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import platform
import re
from statistics import median
import subprocess
import sys
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
BINDING = HERE.parents[1] / "bindings" / "python"
METHODS = ("single", "batch", "fresh_micro", "session_micro")
# Across four rounds each method occupies each position once, and every
# ordered pair occurs once in adjacent positions within a round.
ORDERS = tuple(tuple(METHODS[(start + offset) % 4] for offset in (0, 1, 3, 2))
               for start in range(4))


def fixtures(count):
    """Build expected Markdown independently of the executable and client."""
    pages, answers = [], []
    for n in range(count):
        sections = [
            (f"<p>Take <strong>East</strong> via <a href='/station/{n}'>Station {n}</a>.</p>",
             f"Take **East** via [Station {n}](/station/{n})."),
            ("<ul><li>North</li><li>East</li></ul>", "- North\n- East"),
            ("<pre><code class='language-python'>print(&quot;東京&quot;)\n</code></pre>",
             '```python\nprint("東京")\n```'),
            ("<table><tr><th>Gate</th><th>Time</th></tr>"
             f"<tr><td>{n}</td><td>07:31</td></tr></table>",
             f"| Gate | Time |\n| --- | --- |\n| {n} | 07:31 |"),
            ("<p>Late &amp; early trains<br>Friday</p>", "Late &amp; early trains  \nFriday"),
            ("<ol start='2'><li>First</li><li>Second</li></ol>", "2. First\n3. Second"),
            ("<p>Ferry to <em>Café Pier</em></p>", "Ferry to *Café Pier*"),
        ]
        html = f"<nav>Skip route {n}</nav>"
        answer = ""
        # A page with only navigation and a footer produces valid empty output.
        if n % 8 != 7:
            body, text = sections[n % 8]
            repeats = 1 + (n * 7) % 24
            html += f"<main><h2>Route {n}</h2>{body * repeats}</main>"
            answer = f"## Route {n}\n\n" + "\n\n".join([text] * repeats) + "\n"
        pages.append(html + "<footer>Timetable index</footer>")
        answers.append(answer)
    return pages, answers


def canonical(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True,
                      allow_nan=False).encode("utf-8")


def digest(values):
    # JSON framing keeps empty strings, page boundaries and trailing newlines.
    return sha256(canonical(values)).hexdigest()


def design(smoke):
    count, size, cycles = (8, 2, 1) if smoke else (64, 8, 3)
    pages, answers = fixtures(count)
    groups = [pages[i:i + size] for i in range(0, count, size)]
    return pages, groups, answers, ORDERS * cycles


def convert(client, method, pages, groups):
    if method == "single":
        return [client.markdown(page, main=True) for page in pages]
    if method == "batch":
        return [r.unwrap() for r in client.markdown_many(pages, main=True)]
    if method == "fresh_micro":
        return [r.unwrap() for group in groups for r in client.markdown_many(group, main=True)]
    if method == "session_micro":
        with client.markdown_session(main=True) as worker:
            return [r.unwrap() for group in groups for r in worker.markdown_many(group)]
    raise ValueError("unknown method")


def report(rows, environment, smoke):
    pages, groups, answers, orders = design(smoke)
    expected = digest(answers)
    if len(rows) != len(orders):
        raise ValueError("wrong round count")
    samples = {name: [] for name in METHODS}
    for order, row in zip(orders, rows, strict=True):
        for target, (name, elapsed, fingerprint) in zip(order, row, strict=True):
            if name != target or type(elapsed) is not int or elapsed <= 0:
                raise ValueError("invalid order or wall time")
            if fingerprint != expected:
                raise ValueError("wrong Markdown digest")
            samples[name].append(elapsed)
    session = samples["session_micro"]
    ratios = {}
    for name in METHODS[:-1]:
        paired = [a / b for a, b in zip(session, samples[name], strict=True)]
        ratios[name] = dict(median=median(paired), session_faster=sum(x < 1 for x in paired))
    if set(environment) != {"python", "spider", "binary_sha256", "client_sha256"}:
        raise ValueError("unexpected environment fields")
    for key in ("binary_sha256", "client_sha256"):
        if not re.fullmatch("[0-9a-f]{64}", environment[key]):
            raise ValueError(f"invalid {key}")
    if not re.fullmatch(r"spider \S+", environment["spider"]) or not environment["python"]:
        raise ValueError("missing versions")
    return dict(
        mode="main", smoke=smoke, environment=environment, rounds=len(rows),
        pages_per_method_per_round=len(pages), microbatch_size=len(groups[0]),
        pages_per_method=len(rows) * len(pages), total_pages=len(rows) * len(pages) * len(METHODS),
        inputs_sha256=digest(pages), outputs_sha256=expected, rows=rows,
        median_wall_ns={k: median(v) for k, v in samples.items()},
        paired_session_over=ratios,
    )


def verify(data, smoke):
    rebuilt = report(data["rows"], data["environment"], smoke)
    if canonical(data) != canonical(rebuilt):
        raise ValueError("saved report disagrees with fixtures, design or measurements")


def unique(items):
    obj = dict(items)
    if len(obj) != len(items):
        raise ValueError("duplicate JSON key")
    return obj


def measure(binary, smoke):
    sys.path.insert(0, str(BINDING))
    import blood_spider

    source = BINDING / "blood_spider" / "__init__.py"
    if Path(blood_spider.__file__).resolve() != source:
        raise ValueError("expected the checked-out Python client")

    def hashes():
        return dict(binary_sha256=sha256(binary.read_bytes()).hexdigest(),
                    client_sha256=sha256(source.read_bytes()).hexdigest())

    before = hashes()
    version = subprocess.check_output([binary, "--version"], text=True, timeout=10).strip()
    environment = dict(python=platform.python_version(), spider=version, **before)
    pages, groups, answers, orders = design(smoke)
    client = blood_spider.Spider(binary)
    rows = []
    for order in orders:
        row = []
        for name in order:
            start = perf_counter_ns()
            values = convert(client, name, pages, groups)
            elapsed = perf_counter_ns() - start
            if values != answers:
                raise ValueError(f"{name} returned unexpected Markdown in round {len(rows) + 1}")
            row.append([name, elapsed, digest(values)])
            del values
        rows.append(row)
    if hashes() != before:
        raise ValueError("binary or client changed during run")
    return report(rows, environment, smoke)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    action = cli.add_mutually_exclusive_group(required=True)
    action.add_argument("--spider", type=Path)
    action.add_argument("--verify", type=Path)
    cli.add_argument("--smoke", action="store_true", help="run or verify the reduced design")
    args = cli.parse_args()
    if args.verify:
        saved = json.loads(args.verify.read_text(encoding="utf-8"), object_pairs_hook=unique)
        verify(saved, args.smoke)
        print(f"Verified {saved['rounds']} rounds and {saved['total_pages']} page conversions")
    else:
        print(json.dumps(measure(args.spider.resolve(strict=True), args.smoke), indent=2))
