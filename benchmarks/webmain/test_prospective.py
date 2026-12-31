"""Offline tests using the split manifest, synthetic pages and mocked readers."""

import io
import json
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from subprocess import CompletedProcess, TimeoutExpired
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prospective as p
from prospective import digest, run


def fake_release(root, number, name):
    folder = root / number
    folder.mkdir()
    body = b"\x7fELF\x02\x01" + bytes(12) + b"\x3e\x00" + name.encode()
    archive = folder / f"blood-spider-{number}-linux-x86_64.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        info = tarfile.TarInfo("spider")
        info.size = len(body)
        tar.addfile(info, io.BytesIO(body))
    sums = folder / "SHA256SUMS.txt"
    sums.write_text(f"{digest(archive.read_bytes())}  {archive.name}\n")
    return sums


class Prospective(unittest.TestCase):
    def test_metadata(self):
        cohort, ids, _ = p.select()
        self.assertEqual((len(cohort), len({v[0] for v in cohort.values()}), len(ids)), (212, 147, 545))
        self.assertFalse(cohort.keys() & run.select().keys())

    def test_select_complete_synthetic_set(self):
        source, gold = "<h1>Bridge</h1>", "# Bridge"
        page = {"track_id": "sample", "html": source, "groundtruth_content": gold}
        selected = json.dumps(page).encode() + b"\n"
        other = b'{"track_id":"excluded"}\n'
        raw = selected + other
        key = digest("sample")
        cohort = {key: ["site", digest(source), digest(gold)]}
        ids = {key, digest("excluded")}
        self.assertEqual(p.load_pages(raw, cohort, ids, digest(raw)), {key: (source, gold)})
        for bad in [
            selected,
            other,
            raw + selected,
            raw.replace(b"Bridge", b"Pier", 1),
            raw.replace(b"# Bridge", b"# Pier"),
        ]:
            with self.assertRaises(ValueError):
                p.load_pages(bad, cohort, ids, digest(bad))
        with self.assertRaises(ValueError):
            p.load_pages(raw, cohort, ids, digest(b""))

    def test_release_and_freeze_guards(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            sums = {name: fake_release(root, v, name) for name, v in p.RELEASES.items()}
            frozen = root / "lock.json"
            with (
                patch.object(p, "FROZEN", frozen),
                patch.object(p, "version", p.protocol()["packages"].get),
                patch.object(
                    p.subprocess, "check_output", side_effect=["spider " + v for v in p.RELEASES.values()]
                ),
                patch.object(p.platform, "machine", return_value="x86_64"),
                patch.object(p.sys, "platform", "linux"),
                patch.object(p.sys, "version_info", (3, 12)),
            ):
                _, hashes = p.readers(root, root)
                data = {"protocol": p.protocol(), "sha256": hashes}
                frozen.write_text(json.dumps(data))
                self.assertEqual(p.freeze_bytes()[1], hashes)
                with self.assertRaises(FileExistsError):
                    p.save(frozen, data)
                data["protocol"]["draws"] -= 1
                frozen.write_text(json.dumps(data))
                with self.assertRaisesRegex(ValueError, "protocol"):
                    p.freeze_bytes()
                hashes["candidate"]["binary"] = "a" * 64
                with self.assertRaisesRegex(ValueError, "release differs"):
                    p.readers(root, root, hashes)
                sums["candidate"].write_text("wrong\n")
                with self.assertRaisesRegex(ValueError, "checksum"):
                    p.release(root, p.RELEASES["candidate"])

    def test_guard_and_replay_order(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            report = root / "synthetic.json"
            args = ["runner", "--releases", folder, "--corpus", "unused", "--measure", str(report)]
            with (
                patch.object(sys, "argv", args),
                patch.object(p, "freeze_bytes", return_value=(b"test", {})),
                patch.object(p.subprocess, "check_output", return_value=b"other") as git,
                patch.object(p, "readers", return_value=({}, {})) as readers,
                patch.object(p, "measure") as measure,
                patch.object(p, "select", return_value=({"a": ["site"]}, set(), "")),
                patch.object(run, "interval", return_value=[0, 0]),
            ):
                with self.assertRaisesRegex(ValueError, "commit"):
                    p.main()
                readers.assert_not_called()
                args[-2] = "--replay"
                report.write_text("{}")
                with self.assertRaisesRegex(ValueError, "format"):
                    p.main()
                readers.assert_not_called()
                row = {"words": 1, **dict.fromkeys(p.READERS, run.counts(["a"], "a", "ok"))}
                rows = {"a": row}
                report.write_text(
                    json.dumps(
                        {
                            "freeze_sha256": digest("test"),
                            "python": "3.12.1",
                            "rows": rows,
                            "summary": p.summarize(rows, {"a": ["site"]}),
                        }
                    )
                )
                with self.assertRaisesRegex(ValueError, "commit"):
                    p.main()
                readers.assert_not_called()
                git.return_value = b"test"
                row["previous_text"] = run.counts(["a"], "A", "ok")
                measure.return_value = {"rows": rows}
                with self.assertRaisesRegex(ValueError, "output digest"):
                    p.main()

    def test_failures_count_as_zero(self):
        gold = run.tokens("One two two four")
        for result, expected in [
            (CompletedProcess([], 1, b""), "empty"),
            (CompletedProcess([], 1, b"partial"), "error"),
            (CompletedProcess([], 2, b""), "error"),
            (CompletedProcess([], 0, b" \n"), "empty"),
            (CompletedProcess([], 0, b"\xff"), "error"),
            (TimeoutExpired([], 30), "timeout"),
        ]:
            with patch.object(p.subprocess, "run", side_effect=[result]) as cli:
                row = p.observe("candidate_md", {"candidate": "mock"}, "page", "", gold, None)
                self.assertEqual(row, [0, 0, 0, expected, digest("")])
                cli.assert_called_once_with(
                    ["mock", "markdown", "page", "--main", "--large-file"],
                    capture_output=True,
                    timeout=30,
                    check=False,
                )
        with patch.object(
            p.subprocess, "run", return_value=CompletedProcess([], 0, b"One two two four")
        ) as cli:
            row = p.observe("previous_text", {"previous": "mock"}, "page", "", gold, None)
            self.assertEqual(row[:4], [4, 4, 1, "ok"])
            self.assertEqual(cli.call_args.args[0], ["mock", "article", "page", "--text", "--large-file"])
        with patch.object(run, "extract", side_effect=RuntimeError):
            self.assertEqual(p.observe("trafilatura_text", {}, None, "", gold, None)[3], "error")

    def test_pairing_and_verification(self):
        gold = run.tokens("One two two four")
        full = run.counts(gold, "One two two four", "ok")
        missing = run.counts(gold, "", "error")
        cohort = {"a": ["shared"], "b": ["shared"], "c": ["other"]}
        rows = {k: {**dict.fromkeys(p.READERS, full), "words": 4} for k in cohort}
        rows["a"]["trafilatura_md"] = rows["b"]["trafilatura_md"] = missing
        rows["c"]["candidate_md"] = missing
        summary = p.summarize(rows, cohort)
        pair = summary["paired"]["candidate_md_minus_trafilatura_md"]
        self.assertEqual(pair["difference"], 1 / 3)
        self.assertEqual(pair["paired95"], run.interval({"shared": (2, 2), "other": (-1, 1)}))
        self.assertEqual(pair["statuses"], {"error -> ok": 2, "ok -> error": 1})
        self.assertEqual(summary["readers"]["candidate_md"]["four"], 2 / 3)
        report = {"freeze_sha256": digest("test"), "python": "3.12.1", "rows": rows, "summary": summary}
        p.verify(report, cohort, b"test")
        with self.assertRaises(ValueError):
            p.verify(report, cohort, b"other")
        with self.assertRaises(ValueError):
            p.summarize(dict(reversed(rows.items())), cohort)
        with self.assertRaises(ValueError):
            p.summarize({"a": rows["a"]}, cohort)
        for bad in [
            [4, 4, 1, "error", digest("")],
            [2, 3, 0, "ok", digest("two")],
            [4, 4, 2, "ok", digest("many")],
            [0, 0, 0, "bad", digest("")],
        ]:
            rows["c"]["candidate_md"] = bad
            with self.assertRaises(ValueError):
                p.summarize(rows, cohort)
        rows["c"]["candidate_md"] = run.counts(gold, "", "empty")
        with self.assertRaisesRegex(ValueError, "status"):
            p.verify(report, cohort, b"test")


if __name__ == "__main__":
    unittest.main()
