#!/usr/bin/env python3
"""Exercise a compiled spider without networking. Run python3 scripts/offline.py ./spider."""

import csv
import io
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
PRODUCT = EXAMPLES / "product.json"
ORIGINAL = EXAMPLES / "original.html"
BASELINE = EXAMPLES / "regression.json"
UNCHANGED = {"ok": True, "changes": []}

CATALOG = {
    "rows": "article",
    "key": "sku",
    "fields": [
        {"name": "sku", "css": ":scope", "attr": "id"},
        {"name": "title", "css": "a"},
        {"name": "price", "css": "b", "type": "number"},
        {"name": "qty", "css": "i", "type": "integer"},
        {"name": "active", "css": "em", "type": "boolean"},
        {"name": "url", "xpath": ".//a/@href", "type": "url"},
        {"name": "note", "css": "small", "required": False},
    ],
}
A = """<article id="A"><a href="/a?x=1&amp;y=2">=Café, "青" | [x] &lt;t&gt; &amp; \\ *a_b* `OK`</a>
       <b>29.00</b><i>4</i><em>true</em></article>"""
B = """<article id="B"><a href="/b">Pen</a><b>3.15</b><i>0</i><em>false</em><small>新</small></article>"""


class Offline(unittest.TestCase):
    def test_ferry_announcement_keeps_the_schedule_separate_from_a_request(self):
        page = EXAMPLES / "friday-ferry.html"
        story = self.result("article", page)
        self.assertEqual((story["author"], story["blocks"]), ("Mina Vale", 2))
        focused = self.cli("markdown", page, "--focus")
        for text in [story["text"], focused]:
            self.assertIn("20:15", text)
            self.assertIn("South Pier", text)
            self.assertNotIn("21:00", text)
        self.assertNotIn("East Pier", story["text"])
        self.assertIn("East Pier", focused)
        self.assertIn("21:00", self.cli("markdown", page))

    def test_ferry_announcement_and_reader_requests_have_different_sources(self):
        page = EXAMPLES / "friday-ferry.html"
        schedule = self.result("extract", page, "--css", "#article-body p", "--values")
        self.assertEqual(len(schedule), 2)
        self.assertIn("20:15", schedule[0])
        self.assertIn("South Pier", schedule[0])
        self.assertIn("ticket", schedule[1])
        self.assertNotIn("21:00", " ".join(schedule))
        self.assertNotIn("East Pier", " ".join(schedule))
        replies = self.result("extract", page, "--css", ".comments li", "--values")
        self.assertEqual(len(replies), 3)
        self.assertIn("21:00", replies[0])
        description, = self.result("extract", page, "--css", "[itemprop=description]", "--values")
        self.assertIn("East Pier", description)

    def test_survey_distinguishes_the_list_from_the_finding(self):
        page = EXAMPLES / "shore-survey.html"
        story = self.result("article", page)
        self.assertEqual(story["blocks"], 5)
        intro, *sites, finding = story["text"].split("\n\n")
        self.assertTrue(intro.endswith("a map for each site:"))
        self.assertEqual(sites, ["Reed Bank", "Gull Spit", "Low Marsh"])
        self.assertEqual(finding, "The team recorded nesting pairs only at Reed Bank and Low Marsh. "
                                  "At Gull Spit the observers saw a single adult.")
        guide = (EXAMPLES / "README.md").read_text(encoding="utf-8")
        args = next(shlex.split(line) for line in guide.splitlines()
                    if line.startswith("./spider extract examples/shore-survey.html "))
        paths = self.result("extract", page, *args[3:])
        self.assertEqual(paths, ["/maps/reed-bank", "/maps/gull-spit", "/maps/low-marsh"])

    def test_verify_story_keeps_both_attempts(self):
        def verify(name, code, status):
            proc = subprocess.run([sys.executable, "-IBS", EXAMPLES / "verify_story.py", name],
                                  env=dict(os.environ, SPIDER_BIN=str(self.binary)), cwd=self.folder,
                                  capture_output=True, timeout=35)
            self.assertEqual((proc.returncode, proc.stderr), (code, b""), proc.stdout)
            report = json.loads(proc.stdout)
            self.assertEqual((report["file"], report["status"]), (str(name), status))
            return report

        normal = verify(EXAMPLES / "article.html", 0, "ordinary")
        self.assertIsNone(normal["retry"])
        self.assertEqual(normal["original"]["exit"], 0)

        page = EXAMPLES / "marsh-update.html"
        recovered = verify(page, 0, "recovered")
        self.assertEqual(recovered["original"], {"exit": 1, "article": self.result("article", page, code=1)})
        retry = recovered["retry"]
        self.assertEqual((retry["exit"], retry["blocks"]), (0, 4))
        self.assertIn("more than eighty wading birds", retry["excerpt"])
        self.assertNotIn("Internal field notes", retry["excerpt"])

        self.write("empty.html", "<title>Survey</title><main hidden>No count</main>")
        missing = verify("empty.html", 1, "empty")
        self.assertEqual(missing["original"], missing["retry"])
        self.assertEqual(missing["retry"]["article"]["text"], "")
        (self.folder / "bad.html").write_bytes(b"\xff")
        for name in ("bad.html", "https://example.invalid/story"):
            failed = verify(name, 2, "error")
            self.assertTrue(failed["error"])
            self.assertIsNone(failed["retry"])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.write("page.html", A + B)
        self.write("catalog.json", CATALOG)

    def test_batch_example_preserves_each_file_after_an_empty_reply(self):
        script = EXAMPLES / "focus_batch.py"
        guide, glossary = EXAMPLES / "harbor-guide.html", EXAMPLES / "harbor-glossary.html"
        empty, invalid = self.folder / "closed.html", self.folder / "invalid.html"
        empty.write_text("<main hidden>Do not import</main>", encoding="utf-8")
        invalid.write_bytes(b"\xff")
        env = dict(os.environ, SPIDER_BIN=str(self.binary))

        def read(paths, code):
            result = subprocess.run([sys.executable, "-IBS", script, *paths], env=env, cwd=self.folder,
                                    capture_output=True, check=False, timeout=20)
            self.assertEqual(result.returncode, code, result.stderr)
            self.assertEqual(result.stderr, b"")
            rows = [json.loads(line) for line in result.stdout.splitlines()]
            self.assertEqual([r["file"] for r in rows], list(map(str, paths)))
            return rows

        good = read([guide, glossary], 0)
        self.assertIn("North Pier", good[0]["markdown"])
        self.assertIn("[Tide tables](/tides)", good[1]["markdown"])
        mixed = read([guide, empty, invalid, self.folder / "absent.html", glossary], 1)
        self.assertEqual([mixed[0], mixed[-1]], good)
        self.assertEqual(mixed[1], {"file": str(empty), "status": "empty"})
        self.assertEqual([r["error"] for r in mixed[2:4]], ["invalid_utf8", "file_not_found"])

    def test_corrected_boarding_point(self):
        page = EXAMPLES / "connection-table.html"
        md = self.cli("prose", page, "--markdown")
        self.assertIn("Connections to the [harbor](/map)", md)
        self.assertIn("| [West Pier](/west) | Red line | Weekdays until noon | North entrance |", md)
        self.assertNotIn("South entrance", md)
        for selector, expected in [("td:last-child", "South entrance North entrance"), (".current", "North entrance")]:
            raw = self.cli("extract", page, "--css", "tbody tr:first-child " + selector, "--values")
            self.assertEqual(json.loads(raw), [expected])

    def test_agent_checks_the_destination_with_its_pier(self):
        guide = (EXAMPLES.parent / "docs/agents.md").read_text(encoding="utf-8")
        selector = "tr:has(> td:first-child:contains('Botanical garden')) > td"
        self.assertIn(f'./spider extract examples/harbor-guide.html --css "{selector}" --values', guide)
        pair = ["Botanical garden", "North Pier"]
        self.assertIn(json.dumps(pair), guide)
        page = EXAMPLES / "harbor-guide.html"
        def cells(path):
            return self.result("extract", path, "--css", selector, "--values")

        self.assertEqual(cells(page), pair)
        garden = "<tr><td>Botanical garden</td><td>North Pier</td></tr>"
        other = "<tr><td>Fish market</td><td>West Pier</td></tr>"
        self.write("reordered.html", f"<table>{garden}{other}</table>")
        self.assertEqual(cells("reordered.html"), pair)
        annex = "<tr><td>Botanical garden annex</td><td>East Pier</td></tr>"
        self.write("ambiguous.html", f"<table>{annex}{garden}</table>")
        self.assertEqual(cells("ambiguous.html"), ["Botanical garden annex", "East Pier", *pair])

    def test_harbor_readers(self):
        page = EXAMPLES / "harbor-guide.html"
        broad = self.cli("markdown", page, "--main")
        focus = self.cli("markdown", page, "--focus")
        story = self.cli("prose", page, "--markdown")
        for output in (focus, broad):
            self.assertIn("| Fish market | West Pier |", output)
            self.assertIn("| Botanical garden | North Pier |", output)
        self.assertIn("More trips", broad)
        self.assertNotIn("More trips", focus)
        self.assertIn("## Where to board", focus)
        self.assertNotIn("Botanical garden", story)
        for output in (broad, focus, story):
            self.assertIn("boarding ramp", output)
        self.cli("markdown", page, "--main", "--focus", code=2)

    def test_harbor_glossary(self):
        page = EXAMPLES / "harbor-glossary.html"
        full = self.cli("markdown", page)
        focus = self.cli("markdown", page, "--focus")
        for label in ("Station map", "Lost property"):
            self.assertIn(label, full)
            self.assertNotIn(label, focus)
        self.assertEqual(focus, full[full.index("# Harbor glossary"):])
        self.assertIn("[Berth numbers](/maps/berths)", focus)
        self.assertIn("[Water taxi stops](/maps/pontoons)", focus)
        examples = (EXAMPLES / "README.md").read_text(encoding="utf-8")
        glossary = examples.split("## Keep links with their definitions", 1)[1]
        entry = glossary.split("```markdown\n", 1)[1].split("\n```", 1)[0]
        self.assertIn(entry, focus)

        guide = (EXAMPLES.parent / "docs/agents.md").read_text(encoding="utf-8")
        commands = [shlex.split(line) for line in guide.splitlines()
                    if line.startswith("./spider extract examples/harbor-glossary.html ")]
        labels, paths = [self.result("extract", page, *args[3:]) for args in commands]
        self.assertEqual(labels, ["Boarding ramps", "Tide tables"])
        self.assertEqual(paths, ["/maps/ramps", "/tides"])

    def write(self, path, data):
        if not isinstance(data, str):
            data = json.dumps(data, ensure_ascii=False)
        (self.folder / path).write_text(data, encoding="utf-8")

    def cli(self, *args, code=0, stdin=""):
        proc = subprocess.run([self.binary, *args], cwd=self.folder, input=stdin.encode(),
                              capture_output=True, timeout=15)
        output = proc.stdout.decode()
        error = proc.stderr.decode()
        self.assertEqual(proc.returncode, code, (args, error, output[:500]))
        if code == 2 or (code == 1 and not output):
            self.assertTrue(error.strip(), args)
            self.assertEqual(output, "", args)
        else:
            self.assertEqual(error, "", args)
        return output

    def result(self, *args, **kwargs):
        return json.loads(self.cli(*args, **kwargs))

    def test_resolve_static_article_after_empty_reply(self):
        example = EXAMPLES / "marsh-update.html"
        raw = example.read_text(encoding="utf-8")
        original = self.result("article", example, code=1)
        self.assertEqual((original["text"], original["blocks"]), ("", 0))
        resolved = self.result("article", example, "--resolve-streams")
        self.assertEqual(resolved["blocks"], 4)
        self.assertEqual(resolved["author"], original["author"])
        self.assertNotIn("Internal field notes", resolved["text"])
        self.assertIn("more than eighty wading birds", resolved["text"])
        self.assertEqual(self.cli("article", example, "--large-file", "--text", "--resolve-streams"),
                         resolved["text"] + "\n")
        unsupported = raw.replace('$RS("S:a","P:a")', '$RS("S:a","P:b")')
        loading = '<div class="loading"><div></div></div>'
        self.assertEqual(raw.count(loading), 1)
        siblings = raw.replace(loading, '<div class="headline"></div>\n<div class="body"><div></div></div>')
        busy = raw.replace(loading, '<div></div><div><button>Retry</button></div>')
        frames = "".join(json.dumps(page) + "\n" for page in (siblings, busy, siblings))
        output = self.cli("batch", "article", "--resolve-streams", stdin=frames, code=1)
        first, rejected, last = map(json.loads, output.splitlines())
        self.assertEqual(first, {"ok": True, "article": resolved})
        self.assertFalse(rejected["ok"])
        self.assertEqual(rejected["article"]["text"], "")
        self.assertEqual(last, first)
        ordinary = (EXAMPLES / "article.html").read_text(encoding="utf-8")
        frames = "".join(json.dumps(text) + "\n" for text in (unsupported, raw, ordinary))
        output = self.cli("batch", "article", "--resolve-streams", stdin=frames, code=1)
        missing, recovered, untouched = map(json.loads, output.splitlines())
        self.assertFalse(missing["ok"])
        self.assertEqual(missing["article"]["blocks"], 0)
        self.assertEqual(recovered, {"ok": True, "article": resolved})
        self.assertEqual(untouched["article"], self.result("article", EXAMPLES / "article.html"))
        self.cli("article", example, "--renderer", "unused", "--resolve-streams", code=2)
        self.cli("markdown", example, "--resolve-streams", code=2)
        # Batch flag validation exits before consuming or producing a frame.
        invalid = subprocess.run([self.binary, "batch", "article", "--resolve-streams", "--resolve-streams"],
                                 input=frames.encode(), capture_output=True, timeout=15)
        self.assertEqual((invalid.returncode, invalid.stdout), (2, b""))

    def test_agent_guide_example(self):
        guide = (EXAMPLES.parent / "docs/agents.md").read_text(encoding="utf-8")
        command = next(line for line in guide.splitlines() if line.startswith("./spider extract examples/pier-walk.html "))
        args = shlex.split(command)
        cells = self.result("extract", EXAMPLES / "pier-walk.html", *args[3:])
        self.assertEqual(cells, ["West Pier", "18 minutes along the river"])
        self.assertIn(json.dumps(cells, separators=(",", ":")), guide)

    def test_examples_readme(self):
        # Reproduce the examples ZIP layout without relying on other project files.
        folder = shutil.copytree(EXAMPLES, self.folder / "examples")
        guide = (folder / "README.md").read_text(encoding="utf-8")

        def example(command, code=0):
            self.assertIn("./spider " + command, guide)
            return self.cli(*command.split(), code=code)

        self.assertIn(example("--version").strip(), guide)
        for page, price in (("original", "29.00"), ("changed", "49.00")):
            raw = example(f"extract examples/{page}.html --css .price --values")
            self.assertEqual(json.loads(raw), [price])
        self.assertEqual(json.loads(example("test examples/regression.json")), UNCHANGED)
        for page, status in (("changed", "conflict"), ("moved", "candidate")):
            raw = example(f"extract examples/{page}.html --baseline examples/regression.json", code=1)
            row, = json.loads(raw)
            self.assertIsNone(row["data"]["price"])
            self.assertEqual(row["checks"][-1]["status"], status)

        self.assertEqual(example("extract examples/collection.html --baseline examples/regression.json", code=1), "")

        products = json.loads(example("discover examples/discover.html"))["items"]
        self.assertEqual([(p["name"], p["currency"]) for p in products],
                         [("Field Notes", "USD"), ("Pocket Map", "")])
        offer, = json.loads(example("jsonld examples/jsonld.html --type Offer"))["items"]
        self.assertEqual((offer["pointer"], offer["value"]["price"], offer["value"]["priceCurrency"]),
                         ("/@graph/1/offers", "29.00", "USD"))
        report = json.loads(example("jsonld examples/jsonld.html --type Product"))
        self.assertEqual(report["issues"], [])
        product, = report["items"]
        self.assertEqual(product["value"]["sku"], "FN-18")
        self.assertEqual(product["value"]["offers"], offer["value"])
        display_cmd = "extract examples/jsonld.html --css 'body > p' --values"
        self.assertIn("./spider " + display_cmd, guide)
        displayed = self.result(*shlex.split(display_cmd))
        self.assertEqual(displayed, ["USD 29.00"])
        story = example("article examples/article.html --text")
        self.assertEqual(len(story.strip().split("\n\n")), 2)
        self.assertNotIn("Subscribe", story)
        walk = example("article examples/pier-walk.html --text")
        row = "West Pier 18 minutes along the river"
        self.assertLess(walk.index("Find the path"), walk.index(row))
        self.assertLess(walk.index(row), walk.index("Board the ferry"))
        self.assertIn("adds ten minutes", walk)
        self.assertNotIn("Buy tickets", walk)
        notice = json.loads(example("article examples/harbor-notice.html"))
        self.assertEqual(notice["blocks"], 3)
        self.assertIn("07:15", notice["text"])
        self.assertNotIn("Service updates", notice["text"])
        sections = json.loads(example("extract examples/responsive.html --css section --values"))
        ramp, bags, reminder = (
            "Use the ramp behind the ticket office to reach the bicycle lane.",
            "Remove loose bags before you roll your bike onto the ferry.",
            "Show your bike pass at the gate.",
        )
        times = [f"Check in at least {minutes} minutes before departure." for minutes in (15, 30)]
        self.assertEqual(sections, [ramp, ramp, bags, bags, reminder, reminder, *times])
        cargo = "Cargo bikes need a reservation because only two fit on the lower deck."
        bike = example("article examples/responsive.html --text")
        self.assertEqual(bike.strip().split("\n\n"), [ramp, bags, cargo, reminder, reminder, *times])
        self.assertEqual(self.result("extract", "examples/responsive.html", "--css", "#check-in", "--values"), times)
        schedule = example("collection examples/collection.html --text")
        self.assertEqual(schedule.strip(), "Ferries\n\nWest Pier 08:30\n\nNorth Pier 09:15")
        urls = json.loads(example("seeds examples/import/pages.csv --from csv"))
        self.assertEqual(urls, ["https://example.org/catalog/a", "https://example.org/catalog/b"])

    @unittest.skipIf(sys.platform == "win32", "The import example uses a POSIX executable path")
    def test_agent_import_example(self):
        guide = (EXAMPLES.parent / "docs/agents.md").read_text(encoding="utf-8")
        source = guide.split("```python\n", 1)[1].split("\n```", 1)[0]
        self.write("check-price.py", source)
        (self.folder / "spider").symlink_to(self.binary)
        shutil.copytree(EXAMPLES, self.folder / "examples")
        for page, code, diagnostic in (
            ("original", 0, ""),
            ("changed", 1, "FN-01 price conflict"),
            ("moved", 1, "FN-01 price candidate"),
            ("collection", 1, "no rows matched"),
            ("missing", 2, "expected a regular file"),
        ):
            with self.subTest(page=page):
                run = subprocess.run(
                    [sys.executable, "-I", "check-price.py", f"examples/{page}.html"],
                    cwd=self.folder, timeout=10, capture_output=True, text=True,
                )
                self.assertEqual(run.returncode, code, run.stderr)
                if code:
                    self.assertEqual(run.stdout, "")
                    self.assertIn(diagnostic, run.stderr)
                else:
                    self.assertEqual(run.stderr, "")
                    self.assertEqual(json.loads(run.stdout), dict(sku="FN-01", title="Field Notes", price=29))

    def test_direct_selectors(self):
        self.write("links.html", '<a>plain</a><a href="/a">A &amp; B</a><a href="/b">二</a>')
        args = ("extract", "links.html")
        rows = self.result(*args, "--css", "a")
        self.assertEqual([r["data"]["value"] for r in rows], ["plain", "A & B", "二"])
        links = self.result(*args, "--xpath", "//a/@href")
        self.assertEqual(links, self.result(*args, "--css", "a", "--attr", "href"))
        self.assertEqual([r["data"]["value"] for r in links], ["/a", "/b"])
        self.assertEqual(self.result(*args, "--css", "h1", code=1), [])

    def test_value_list(self):
        self.write("values.html", '<a href="a">α &amp; β</a><a></a><a href="a">α &amp; β</a>')
        args = ("extract", "values.html", "--values")
        self.assertEqual(self.result(*args, "--css", "a"), ["α & β", "", "α & β"])
        self.assertEqual(self.result(*args, "--css", "a", "--attr", "href"), ["a", "a"])
        self.assertEqual(self.result(*args, "--xpath", "//a/@href"), ["a", "a"])
        self.assertEqual(self.result(*args, "--css", "h1", code=1), [])
        self.cli(*args, "--css", "a", "--output", "out.json")
        self.assertEqual(json.loads((self.folder / "out.json").read_bytes()), ["α & β", "", "α & β"])
        self.cli(*args, "--css", "a", "--format", "jsonl", code=2)
        self.cli(*args, "--schema", "catalog.json", code=2)

    def test_exports(self):
        args = ("extract", "page.html", "--schema", "catalog.json", "--format")
        rows = self.result(*args, "json")
        title = '=Café, "青" | [x] <t> & \\ *a_b* `OK`'
        self.assertEqual([r["key"] for r in rows], ["A", "B"])
        self.assertTrue(all(r["ok"] and r["source"] == "file" for r in rows))
        self.assertEqual(rows[0]["data"], dict(sku="A", title=title, price=29, qty=4,
                                              active=True, url="/a?x=1&y=2", note=None))
        self.assertIs(rows[0]["data"]["active"], True)
        self.assertEqual(rows[0]["checks"][-1]["status"], "absent")
        self.assertIs(rows[1]["data"]["active"], False)
        self.assertIs(type(rows[1]["data"]["qty"]), int)
        self.assertEqual(rows[1]["data"]["price"], 3.15)
        self.assertEqual(self.cli(*args, "jsonl", "--output", "rows out.jsonl"), "")
        lines = (self.folder / "rows out.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertEqual([json.loads(line) for line in lines], rows)

        raw = self.cli(*args, "csv")
        self.assertEqual(raw.count("\r\n"), 3)
        header, first, second = csv.reader(io.StringIO(raw), strict=True)
        self.assertEqual(header, ["_source", "_key", "_status", *rows[0]["data"]])
        self.assertEqual(first, ["file", "A", "ok", "A", "'" + title, "29.00", "4", "true", "/a?x=1&y=2", ""])
        self.assertEqual(second[-4:], ["0", "false", "/b", "新"])

        header, separator, first, second = self.cli(*args, "markdown").splitlines()
        self.assertIn(" | title | price | ", header)
        self.assertEqual(separator, "|" + " --- |" * 10)
        self.assertIn(r'=Café, "青" \| \[x\] &lt;t&gt; &amp; \\ \*a\_b\* \`OK\`', first)
        self.assertIn(" | 29.00 | 4 | true | /a?x=1&amp;y=2 |  |", first)
        self.assertIn(" | false | /b | 新 |", second)

    def test_invalid_types(self):
        bad = A.replace("29.00", "29 USD").replace(">4<", ">01<").replace("true", "yes")
        self.write("bad.html", bad.replace("/a?", "javascript:"))
        row, = self.result("extract", "bad.html", "--schema", "catalog.json", code=1)
        self.assertFalse(row["ok"])
        for check in row["checks"][2:6]:
            self.assertEqual(check["status"], "invalid")
            self.assertIsNone(row["data"][check["name"]])
        self.cli("record", "bad.html", "--schema", "catalog.json", code=1)

    def test_schema_errors(self):
        field = {"name": "title", "css": "a"}
        invalid = [
            '{"fields":', '{"fields":[],"fields":[{"name":"x","css":"a"}]}',
            r'{"fields":[{"name":"x","css":"a","\u0063ss":"b"}]}',
            {"fields": [field], "unexpected": True}, {"fields": []},
            {"fields": [field, field]}, {"fields": [dict(field, type="money")]},
            {"fields": [dict(field, xpath="//a")]}, {"fields": [dict(field, required="false")]},
            {"fields": [dict(field, required=False)], "key": "title"},
            {"fields": [dict(field, selector="a")]}, {"fields": [field], "key": "missing"},
        ]
        for data in invalid:
            with self.subTest(schema=data):
                self.write("bad.json", data)
                self.cli("extract", "page.html", "--schema", "bad.json", code=2)

    def test_snapshots(self):
        args = ("record", "page.html", "--schema", "catalog.json")
        self.assertEqual(self.cli(*args, "--output", "before.json"), "")
        self.assertEqual(self.result("test", "before.json"), UNCHANGED)
        self.write("page.html", B + A)
        test = ("test", "before.json", "--against", "page.html")
        self.assertEqual(self.result(*test), UNCHANGED)
        self.write("page.html", B.replace("3.15", "4.05") + A)
        expected = {"ok": False, "changes": [
            dict(key="B", field="price", before="3.15", after="4.05", reason="value")
        ]}
        self.assertEqual(self.result(*test, code=1), expected)
        self.cli(*args, "--output", "after.json")
        self.assertEqual(self.result("diff", "before.json", "after.json", code=1), expected)
        self.write("catalog.json", {})
        self.write("page.html", "")
        self.assertEqual(self.result("test", "before.json"), UNCHANGED)
        rows = self.result("replay", "before.json")
        self.assertEqual([(r["source"], r["data"]["price"]) for r in rows],
                         [("snapshot", 29), ("snapshot", 3.15)])
        self.write("other.json", {"fields": [{"name": "link", "xpath": "//article[@id='B']/a/@href"}]})
        row, = self.result("replay", "before.json", "--schema", "other.json")
        self.assertEqual(row["data"], {"link": "/b"})

    def test_keys_and_schema_drift(self):
        args = ("record", "page.html", "--schema", "catalog.json")
        self.cli(*args, "--output", "before.json")
        self.write("catalog.json", dict(CATALOG, rows="article[id]"))
        self.cli(*args, "--output", "after.json")
        delta = self.result("diff", "before.json", "after.json", code=1)
        self.assertEqual([c["reason"] for c in delta["changes"]], ["schema"])
        self.write("page.html", A + B.replace('id="B"', 'id="C"'))
        delta = self.result("test", "before.json", "--against", "page.html", code=1)
        self.assertCountEqual([(c["key"], c["reason"]) for c in delta["changes"]],
                              [("B", "removed"), ("C", "added")])
        self.cli("extract", "page.html", "--baseline", "before.json", code=1)
        self.write("page.html", "<p>Out of stock</p>")
        delta = self.result("test", "before.json", "--against", "page.html", code=1)
        self.assertFalse(delta["ok"])
        self.assertEqual([(c["key"], c["reason"]) for c in delta["changes"]],
                         [("A", "removed"), ("B", "removed")])
        for html in (A + A, A.replace('id="A"', ""), "<p>empty</p>"):
            self.write("page.html", html)
            self.cli(*args, code=1)
        self.write("page.html", A + B)
        self.write("catalog.json", dict(CATALOG, key=""))
        self.cli(*args, code=1)

    def test_snapshot_errors(self):
        raw = BASELINE.read_text(encoding="utf-8")
        snap = json.loads(raw)
        row, = snap["expected"]
        bad_number = json.loads(raw)
        bad_number["expected"][0]["fields"][-1]["value"] = "29 USD"
        cases = {
            "truncated": raw[:50],
            "duplicate version": '{"version":1,' + raw[1:],
            "unsupported version": dict(snap, version=999),
            "no rows": dict(snap, expected=[]),
            "duplicate row": dict(snap, expected=[row, row]),
            "key mismatch": dict(snap, expected=[dict(row, key="wrong")]),
            "missing field": dict(snap, expected=[dict(row, fields=row["fields"][:-1])]),
            "unverified": raw.replace('"status":"ok"', '"status":"candidate"', 1),
            "invalid number": bad_number,
        }
        for name, invalid in cases.items():
            with self.subTest(snapshot=name):
                self.write("bad.json", invalid)
                self.cli("test", "bad.json", code=2)

    def test_review(self):
        self.assertEqual(self.result("test", BASELINE), UNCHANGED)
        for file, status in [("changed.html", "conflict"), ("moved.html", "candidate")]:
            html = EXAMPLES / file
            args = ("extract", html, "--baseline", BASELINE)
            row, = self.result(*args, code=1)
            self.assertFalse(row["ok"])
            self.assertIsNone(row["data"]["price"])
            check = row["checks"][-1]
            self.assertEqual(check["status"], status)
            if status == "candidate":
                self.assertEqual(check["value"], "29.00")
                self.assertTrue(0 < check["confidence"] < 100)
                self.assertIn("[itemprop=price]", check["detail"])
            else:
                self.assertEqual((check["value"], check["witness_value"]), ("49.00", "29.00"))
            _, cells = csv.reader(io.StringIO(self.cli(*args, "--format", "csv", code=1)))
            self.assertEqual((cells[2], cells[-1]), ("price=" + status, ""))
            delta = self.result("test", BASELINE, "--against", html, code=1)
            self.assertEqual([(c["field"], c["reason"]) for c in delta["changes"]], [("price", status)])
            self.cli("record", html, "--schema", PRODUCT, "--output", "unverified.json", code=1)
            self.assertFalse((self.folder / "unverified.json").exists())

    def test_structural_review_without_witness(self):
        spec = json.loads(PRODUCT.read_text(encoding="utf-8"))
        del spec["fields"][-1]["witness"]
        self.write("single.json", spec)
        self.cli("record", ORIGINAL, "--schema", "single.json", "--output", "single.snap")
        # The value has changed too. Evidence of identity must come from markup.
        moved = (EXAMPLES / "moved.html").read_text(encoding="utf-8").replace("29.00", "35.00")
        self.write("new.html", moved)
        args = ("extract", "new.html", "--baseline", "single.snap")
        row, = self.result(*args, code=1)
        check = row["checks"][-1]
        self.assertEqual((check["status"], check["value"]), ("candidate", "35.00"))
        self.assertIsNone(row["data"]["price"])
        self.assertIn("[itemprop=price]", check["detail"])
        # A second equally plausible element with the old value cannot break a tie.
        self.write("new.html", moved.replace("</div>", '<strong itemprop="price">29.00</strong></div>'))
        row, = self.result(*args, code=1)
        self.assertEqual(row["checks"][-1]["status"], "ambiguous")
        self.assertIsNone(row["data"]["price"])

    def test_arguments_and_limits(self):
        self.assertIn("extract", self.cli("--help"))
        self.assertTrue(self.cli("--version").startswith("spider "))
        extract = ("extract", "page.html")
        for args in [
            (), ("unknown", "page.html"), ("fetch", "page.html"), ("mcp", "--output", "bad"),
            ("record", "page.html"), ("diff", BASELINE), ("replay", BASELINE, "--css", "a"),
            extract, (*extract, "--css"), (*extract, "--css", "a", "--css", "b"),
            (*extract, "--attr", "href"), (*extract, "--css", "a", "--xpath", "//a"),
            (*extract, "--schema", "catalog.json", "--baseline", BASELINE),
            (*extract, "--css", "["), (*extract, "--xpath", "//a/text()"),
            (*extract, "--xpath", "//a/@href", "--attr", "href"),
            (*extract, "--css", "a", "--format", "yaml"), (*extract, "--css", "a", "--timeout-ms", "500"),
            (*extract, "--css", "a", "--output", "./page.html"),
            (*extract, "--schema", "catalog.json", "--output", "catalog.json"),
        ]:
            with self.subTest(args=args):
                self.cli(*args, code=2)
        self.assertEqual((self.folder / "page.html").read_text(encoding="utf-8"), A + B)
        for data in [b"<a>\xff</a>", b"<a>x</a>" * 1001, b"x" * (2 * 1024 * 1024 + 1)]:
            (self.folder / "page.html").write_bytes(data)
            self.cli(*extract, "--css", "a", code=2)

    def test_mcp(self):
        schema = json.loads(PRODUCT.read_text(encoding="utf-8"))
        before = ORIGINAL.read_text(encoding="utf-8").replace("Field Notes", "東京 🐍")
        extract = dict(html=before, schema=schema)
        compare = dict(before=before, after=before.replace("29.00", "30.00"), schema=schema)
        init = dict(protocolVersion="2025-06-18", capabilities={}, clientInfo=dict(name="offline", version="1"))
        requests = [
            dict(id=1, method="initialize", params=init),
            dict(method="notifications/initialized"),
            dict(id="list", method="tools/list"),
        ]

        def call(id_, name, arguments):
            requests.append(dict(id=id_, method="tools/call", params=dict(name=name, arguments=arguments)))

        supplied = "<nav>Menu</nav><main><h1>東京</h1><p>Adult fare</p></main>"
        read = dict(html=supplied, mode="main_markdown")
        for mode in ("markdown", "main_markdown", "article", "collection"):
            call(mode, "spider_read", dict(read, mode=mode))
        call("empty", "spider_read", dict(read, html="<nav>Only a menu</nav>"))
        call("bad-mode", "spider_read", dict(read, mode="json"))
        call("network", "spider_read", dict(read, url="https://example.invalid/"))
        call("path", "spider_read", dict(read, file="page.html"))
        call("missing", "spider_read", {"mode": "article"})
        call(2, "spider_extract", extract)
        call(3, "spider_compare", compare)
        call(4, "spider_extract", dict(extract, file="page.html"))
        call(5, "spider_compare", dict(compare, url="https://example.invalid/"))
        call(6, "spider_extract", dict(extract, schema={"fields": []}))
        call(7, "spider_compare", dict(compare, before=before.replace("29.00", "USD")))
        call(8, "spider_unknown", {})
        call(10, "spider_compare", dict(compare, after="<p>Out of stock</p>"))
        call(9, "spider_extract", dict(extract, html=(EXAMPLES / "changed.html").read_text(encoding="utf-8")))

        wire = "".join(json.dumps(dict(req, jsonrpc="2.0"), ensure_ascii=False) + "\n" for req in requests)
        replies = [json.loads(line) for line in self.cli("mcp", stdin=wire).splitlines()]
        self.assertTrue(all(msg["jsonrpc"] == "2.0" for msg in replies))
        self.assertEqual([msg["id"] for msg in replies], [r["id"] for r in requests if "id" in r])
        by_id = {msg["id"]: msg for msg in replies}
        hello = by_id[1]["result"]
        self.assertEqual(hello["protocolVersion"], init["protocolVersion"])
        self.assertIn("tools", hello["capabilities"])
        tools = {tool["name"]: tool["inputSchema"] for tool in by_id["list"]["result"]["tools"]}
        self.assertEqual(set(tools), {"spider_extract", "spider_compare", "spider_read"})
        for name, args in [("spider_extract", extract), ("spider_compare", compare), ("spider_read", read)]:
            self.assertEqual(set(tools[name]["properties"]), set(args))
            self.assertFalse(tools[name]["additionalProperties"])

        def payload(id_):
            result = by_id[id_]["result"]
            self.assertFalse(result.get("isError"))
            item, = result["content"]
            self.assertEqual(item["type"], "text")
            return json.loads(item["text"])

        row, = payload(2)
        self.assertEqual(row["data"], dict(sku="FN-01", title="東京 🐍", price=29))
        delta = payload(3)
        self.assertEqual(delta["changes"], [
            dict(key="FN-01", field="price", reason="value", before="29.00", after="30.00")
        ])
        self.assertEqual(delta["rows"][0]["data"]["price"], 30)
        self.assertEqual(payload("empty"), {"ok": False, "markdown": ""})
        self.assertIn("Menu", payload("markdown")["markdown"])
        self.assertNotIn("Menu", payload("main_markdown")["markdown"])
        self.assertIn("# 東京", payload("main_markdown")["markdown"])
        for mode in ("article", "collection"):
            self.assertIn("text", payload(mode)[mode])
        for id_ in (4, 5, 6, 7, "bad-mode", "network", "path", "missing"):
            self.assertIs(by_id[id_]["result"]["isError"], True)
        self.assertEqual(by_id[8]["error"]["code"], -32602)
        self.assertEqual(payload(10)["rows"], [])
        self.assertEqual([(c["key"], c["reason"]) for c in payload(10)["changes"]],
                         [("FN-01", "removed")])
        row, = payload(9)
        self.assertIsNone(row["data"]["price"])
        self.assertEqual(row["checks"][-1]["status"], "conflict")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python3 scripts/offline.py ./spider")
    Offline.binary = Path(sys.argv.pop()).resolve(strict=True)
    unittest.main()
