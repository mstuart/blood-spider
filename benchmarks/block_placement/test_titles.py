"""Exercise the supplemental runner with simulated batches and the archived peer report."""

import json
import sys
import unittest
from copy import deepcopy
from pathlib import Path
from subprocess import CompletedProcess
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import titles
from titles import run


class Titles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pages = run.fixtures()
        cls.archive = titles.peers(cls.pages)

    def simulate(self, changed=False):
        calls = []

        def batch(cmd, *, input, **kwargs):
            calls.append(cmd[1:])
            self.assertEqual([json.loads(s) for s in input.splitlines()], [p.html for p in self.pages.values()])
            lines = []
            for i, page in enumerate(self.pages.values()):
                title = run.STORIES[page.kind][0]
                body = " ".join(page.words[len(run.tokens(title)):])
                if changed and i == 0:
                    body = ""
                if "--include-title" in cmd:
                    body = f"# {title}\n\n" + body
                    if changed and i == 1:
                        body += " extra"
                lines.append(json.dumps(dict(ok=bool(body), markdown=body)))
            return CompletedProcess(cmd, int(changed and len(calls) == 1), "\n".join(lines).encode())

        with (patch.object(run, "version", titles.PARSER.get), patch.object(run, "engine"),
              patch.object(run, "parse", lambda md, _: dict(markdown=md, text=md, links=[])),
              patch.object(titles.subprocess, "check_output", return_value=b"spider 0.0.0"),
              patch.object(titles.subprocess, "run", side_effect=batch)):
            report = titles.measure(self.pages, self.archive, Path(__file__))
        self.assertEqual(calls, [run.COMMAND, [*run.COMMAND, "--include-title"]])
        return report

    def test_modes(self):
        result = self.simulate()
        self.assertEqual(len(result["exact_title_additions"]), 48)
        self.assertEqual(result["summary"]["default"]["all"]["ordered_article"], 0)
        titled = result["summary"]["include_title"]["all"]
        self.assertEqual((titled["ordered_article"], titled["mean_word_f1"], titled["clean"]), (48, 1, 24))
        for peer in run.PEERS:
            self.assertEqual(result["archived_peers"]["summary"][peer], self.archive["summary"][peer]["all"])
        changed = self.simulate(changed=True)
        self.assertEqual(changed["exact_title_additions"], list(self.pages)[2:])
        self.assertEqual(changed["summary"]["default"]["all"]["covered"], 47)

    def test_tamper(self):
        saved = self.simulate()
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "report.json"
            path.write_text(json.dumps(saved))
            self.assertEqual(titles.verify(path, self.pages, self.archive), saved)
            for fields, value in [
                (("commands", "include_title"), run.COMMAND), (("runner_sha256",), "f" * 64),
                (("archived_peers", "report_sha256"), "a" * 64), (("exact_title_additions",), []),
                (("summary", "default", "all", "ordered_article"), 1), (("binary", "exits", "default"), 1),
                (("replies", next(iter(self.pages)), "default", "status"), "empty"),
                (("outputs", next(iter(saved["outputs"])), "markdown"), "tampered"),
            ]:
                changed = deepcopy(saved)
                node = changed
                for key in fields[:-1]:
                    node = node[key]
                node[fields[-1]] = value
                del changed["report_sha256"]
                changed["report_sha256"] = run.digest(run.canonical(changed))
                path.write_text(json.dumps(changed))
                with self.subTest(fields=fields), self.assertRaises(ValueError):
                    titles.verify(path, self.pages, self.archive)


if __name__ == "__main__":
    unittest.main()
