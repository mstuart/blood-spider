import io
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import feedparser

one, two = "https://news.test/one", "https://news.test/two"
cases = {
    "default": (f"<item><guid>{one}</guid></item>", [one]),
    "explicit": (f'<item><guid isPermaLink="true">{two}</guid></item>', [two]),
    "opaque": (f'<item><guid isPermaLink="false">{one}</guid></item>', []),
    "preferred-link": (f"<item><guid>{one}</guid><link>{two}</link></item>", [two]),
    "mixed": (
        f"<item><guid><![CDATA[{one}]]></guid></item><item><link>{two}</link></item><item><guid>{two}</guid></item>",
        [one, two],
    ),
}
results = {}
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / "rss.xml"
    for name, (body, expected) in cases.items():
        doc = f'<rss version="2.0"><channel><title>News</title><link>https://news.test/</link><description>Daily</description>{body}</channel></rss>'
        path.write_text(doc)
        rss = feedparser.parse(io.BytesIO(doc.encode()))
        assert not rss.bozo
        ref = list(dict.fromkeys(e.link for e in rss.entries if "link" in e))
        run = subprocess.run(
            [sys.argv[1], "seeds", path, "--from", "feed"], capture_output=True, check=False, timeout=10
        )
        actual = json.loads(run.stdout) if run.returncode in (0, 1) else {"exit": run.returncode}
        results[name] = {"expected": expected, "spider": actual, "feedparser": ref}
scores = {
    impl: sum(row[impl] == row["expected"] for row in results.values()) for impl in ("spider", "feedparser")
}
print(
    json.dumps(
        {
            "scores": scores,
            "total": len(cases),
            "feedparser_version": feedparser.__version__,
            "cases": results,
        }
    )
)
