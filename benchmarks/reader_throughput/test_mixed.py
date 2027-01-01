"""Exercise both builds, replay and the 97/291 split without readers or corpus."""

import copy
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mixed
import protocol as p
import blood_spider


class MixedTest(unittest.TestCase):
    def setUp(self):
        keys = [f"{i:03}" for i in range(388)]
        cohort = {k: ["site", "html", "gold"] for k in keys}
        sizes = [len(json.dumps(k)) for k in keys]
        self.enterContext(patch.object(p, "FRAME_PIN", p.fingerprint(sizes)))
        sample = p.sample(cohort, sizes, False)
        self.win = sample[0]
        self.loss = min(set(keys) - set(sample))
        gold = "a b c d"
        full = [4, 4, 1, "ok", p.digest(gold)]
        prior = dict.fromkeys(keys, dict(words=4, trafilatura_md=full))
        self.enterContext(patch.object(p, "inputs", return_value=(cohort, prior, set(), "synthetic")))
        pages = {k: (k, gold) for k in keys}
        self.enterContext(patch.object(p.prospective, "load_pages", return_value=pages))
        self.enterContext(patch.object(mixed.sys, "version_info", (3, 12, 0)))
        self.enterContext(patch.object(mixed.platform, "python_version", return_value="3.12.0"))
        self.enterContext(patch.object(mixed, "version", side_effect=p.prospective.protocol()["packages"].get))
        self.enterContext(patch.object(mixed.measure, "engine", return_value=None))
        self.enterContext(patch.object(mixed.measure, "plain", side_effect=lambda s, md: s))
        self.files = {name: Mock() for name in mixed.VERSIONS}
        for name, binary in self.files.items():
            binary.read_bytes.return_value = name.encode()
        def cli_version(cmd, **kwargs):
            return mixed.VERSIONS[cmd[0].read_bytes().decode()]

        def client(binary):
            def reply(batch):
                key, = batch
                if key == self.win and binary == self.files["baseline"]:
                    return [SimpleNamespace(ok=False, value=None, error="limit")]
                if key == self.loss and binary == self.files["spider"]:
                    return [SimpleNamespace(ok=False, value="", error=None)]
                return [SimpleNamespace(ok=True, value=self.output, error=None)]

            session = MagicMock()
            session.__enter__.return_value.prose_many.side_effect = reply

            def open_session(**kwargs):
                self.assertEqual(kwargs, dict(markdown=True, large_file=True))
                return session

            return SimpleNamespace(prose_session=open_session)

        self.output = gold
        self.versions = self.enterContext(patch.object(mixed.subprocess, "check_output", side_effect=cli_version))
        self.enterContext(patch.object(blood_spider, "Spider", side_effect=client))
        self.corpus = Mock()
        self.report = mixed.compare(self.files, self.corpus)

    def test_scores(self):
        mixed.verify(json.loads(json.dumps(self.report)))
        summary = self.report["summary"]
        sample, other, all_pages = summary["sample"], summary["other"], summary["all"]
        self.assertEqual([g["pages"] for g in [sample, other, all_pages]], [97, 291, 388])
        self.assertEqual(sample["readers"]["baseline"]["statuses"]["error"], 1)
        self.assertEqual(other["readers"]["spider"]["statuses"]["empty"], 1)
        self.assertEqual(all_pages["changed_from_baseline"], 2)
        for metric in ("word_f1", "four_f1"):
            self.assertEqual(sample["readers"]["baseline"][metric], 96 / 97)
            self.assertEqual(other["readers"]["spider"][metric], 290 / 291)
            self.assertEqual(all_pages["readers"]["trafilatura_md"][metric], 1)
            self.assertEqual(all_pages["paired"]["spider_minus_baseline"][metric],
                             dict(wins=1, losses=1, ties=386, difference=0))
            self.assertEqual(all_pages["paired"]["spider_minus_trafilatura_md"][metric]["losses"], 1)

    def test_release_pair(self):
        with self.assertRaises(ValueError):
            mixed.verify(self.report, mixed.NEXT)
        with self.assertRaises(ValueError):
            mixed.compare(self.files, self.corpus, self.report, mixed.NEXT)
        self.report["environment"]["versions"] = mixed.NEXT.copy()
        self.report["summary"] = mixed.summarize(self.report, mixed.NEXT)
        mixed.verify(self.report, mixed.NEXT)
        with self.assertRaises(ValueError):
            mixed.verify(self.report)

    def test_tampering(self):
        for change in (
            lambda d: d["frame_bytes"].pop(),
            lambda d: d["rows"].pop(self.loss),
            lambda d: d["rows"][self.loss].pop("baseline"),
            lambda d: d["rows"][self.win]["baseline"].__setitem__(3, "ok"),
            lambda d: d["rows"][self.win]["spider"].__setitem__(1, 3),
            lambda d: d["rows"][self.win]["spider"].__setitem__(4, p.digest("changed")),
            lambda d: d["environment"]["versions"].update(spider="spider 0.46.0"),
            lambda d: d["environment"]["binary_sha256"].update(spider=p.digest("baseline")),
            lambda d: d["summary"]["other"].update(pages=290),
        ):
            broken = copy.deepcopy(self.report)
            change(broken)
            with self.assertRaises(ValueError):
                mixed.verify(broken)

    def test_replay(self):
        def replay():
            return mixed.compare(self.files, self.corpus, self.report)

        self.assertEqual(replay(), self.report)
        self.output = "d c b a"
        with self.assertRaisesRegex(ValueError, "output"):
            replay()
        self.versions.side_effect = None
        self.versions.return_value = "spider 0.45.0"
        with self.assertRaisesRegex(ValueError, "version"):
            replay()
        self.files["baseline"].read_bytes.return_value = b"different"
        with self.assertRaisesRegex(ValueError, "reader changed"):
            replay()


if __name__ == "__main__":
    unittest.main()
