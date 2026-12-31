"""Check the selection and measurement rules without running a reader."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run

cohort = run.select()
assert len(cohort) == 176
assert len({v[0] for v in cohort.values()}) == 158
assert run.tokens("ÉtéＡ 你好 123!") == ["étéa", "你", "好", "123"]
assert run.tokens("西x文abc東") == ["西", "x", "文", "abc", "東"]
gold = run.tokens("Alpha beta beta delta")
row = run.counts(gold, "Alpha beta beta delta", "ok")
assert row[:3] == [4, 4, 1]
assert run.f1(row, 4, 1) == run.f1(row, 4, 4) == 1
assert run.counts(gold, "Alpha beta delta", "ok")[:3] == [3, 3, 0]
missing = run.counts(gold, "", "error")
assert run.f1(missing, 4, 1) == 0
data = {k: dict.fromkeys(run.READERS, row) | {"words": 4} for k in ("a", "b")}
data["a"]["text"] = data["b"]["text"] = missing
result = run.summarize(data, {"a": ["site"], "b": ["site"]})
assert result["text"]["errors"] == 2
assert result["article"]["paired95"] == [1.0, 1.0]
data["a"]["article"] = [2, 10, 0, "ok", row[-1]]
try:
    run.summarize(data, {"a": ["site"], "b": ["site"]})
except ValueError:
    pass
else:
    raise AssertionError("invalid overlap accepted")
if "--markdown" in sys.argv:
    md = run.engine()
    assert run.tokens(run.plain("[A](https://example.org) and **B**", md)) == ["a", "and", "b"]
    assert run.tokens(run.plain("|A|B|\n|--|--|\n|1|2|\n", md)) == ["a", "b", "1", "2"]
    assert run.tokens(run.plain("<script>x</script>\n\n1", md)) == ["1"]
    assert run.tokens(run.plain("", md)) == []
print("Verified the WebMainBench split, tokens, error counts and paired comparison")
