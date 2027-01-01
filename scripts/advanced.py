"""Exercise isolated XPath evaluation and opt-in adaptive extraction."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

exe = Path(sys.argv[1]).resolve()
examples = Path(__file__).resolve().parents[1] / "examples"


def cli(*args, code=0):
    child = subprocess.run([exe, *args], capture_output=True, cwd=folder, timeout=15)
    assert child.returncode == code, (args, child.returncode, child.stderr[:300])
    if code == 2:
        assert not child.stdout and child.stderr
        return None
    return json.loads(child.stdout)


with tempfile.TemporaryDirectory() as temp:
    folder = Path(temp)
    (folder / "page.html").write_text("<main><p id='a'>Café <em>茶</em></p><p>B</p></main>", encoding="utf-8")
    query = ("xpath", "page.html", "--xpath")
    assert cli(*query, "//em/parent::p | //p[2]") == ["Café 茶", "B"]
    assert cli(*query, "//p[2]/preceding-sibling::*/@id") == ["a"]
    assert cli(*query, "concat('a', normalize-space(//p[1]))") == "aCafé 茶"
    assert cli(*query, "count(//p)") == 2
    assert cli(*query, "boolean(//x)") is False
    assert cli(*query, "//x", code=1) == []
    assert cli(*query, "//p[", code=2) is None
    assert cli(*query, "document('/etc/passwd')", code=2) is None
    equipment = examples / "articles/library-equipment.html"
    width = '//main/dl/dt[normalize-space(.)="Width"]/following-sibling::*[1][self::dd]'
    answer = ["90 cm between the outside edges of the frame"]
    assert cli("xpath", equipment, "--xpath", width) == answer
    changed = folder / "dimensions.html"
    original = equipment.read_text()
    changed.write_text(original.replace(">Height<", ">Width when folded<"))
    assert cli("xpath", changed, "--xpath", width) == answer
    changed.write_text(original.replace("</dt><dd>90", "</dt><dt>Depth</dt><dd>90"))
    assert cli("xpath", changed, "--xpath", width, code=1) == []
    changed.write_text(original.replace(">Height<", ">Width<"))
    assert len(cli("xpath", changed, "--xpath", width)) == 2
    (folder / "test.xml").write_text('<x xmlns="urn:a"><t>3</t><t>5</t></x>')
    xml = ("xpath", "test.xml", "--xml", "--xpath")
    assert cli(*xml, "sum(//default:t)") == 8
    (folder / "test.xml").write_text('<!DOCTYPE x [<!ENTITY name "invalid">]><x>&name;</x>')
    cli(*xml, "string(/x)", code=2)
    snap = examples / "regression.json"
    original = snap.read_bytes()
    args = ("extract", examples / "moved.html", "--baseline", snap)
    assert cli(*args, code=1)[0]["data"]["price"] is None
    result = cli(*args, "--recover-at", "75")[0]
    assert result["ok"] and result["checks"][2]["status"] == "recovered"
    assert result["data"]["price"] == 29 and snap.read_bytes() == original
    assert not cli(*args, "--recover-at", "81", code=1)[0]["ok"]
    for value in ("74", "101", "80.1"):
        cli(*args, "--recover-at", value, code=2)
    cli("extract", examples / "original.html", "--css", "h1", "--recover-at", "90", code=2)
    conflict = cli("extract", examples / "changed.html", "--baseline", snap, "--recover-at", "75", code=1)
    assert conflict[0]["checks"][2]["status"] == "conflict" and conflict[0]["data"]["price"] is None
    print("Full XPath and recovery checks passed")
