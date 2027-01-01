"""Exercise hierarchical chart labels through the document CLI on temporary PPTX files."""

from pathlib import Path
from tempfile import TemporaryDirectory

from documents import C, P, REL, archive, relations, run

MAIN = "ppt/presentation.xml"
CHART = "ppt/charts/regions.xml"
PARTS = {
    MAIN: f'<p:presentation xmlns:p="{P}" xmlns:r="{REL}"><p:sldIdLst>'
    '<p:sldId r:id="r1"/></p:sldIdLst></p:presentation>',
    "ppt/_rels/presentation.xml.rels": relations(("slide", "slides/market.xml")),
    "ppt/slides/market.xml": f'<p:sld xmlns:p="{P}" xmlns:c="{C}" xmlns:r="{REL}">'
    '<c:chart r:id="r1"/></p:sld>',
    "ppt/slides/_rels/market.xml.rels": relations(("chart", "../charts/regions.xml")),
}


def points(entries):
    return "".join(f'<c:pt idx="{i}"><c:v>{label}</c:v></c:pt>' for i, label in entries)


def check(file):
    def read(categories, status=0):
        xml = f"""<c:chartSpace xmlns:c="{C}"><c:chart><c:plotArea><c:barChart>
          <c:ser><c:cat>{categories}</c:cat>
          <c:val><c:numLit>{points(enumerate([20, 10, 30, 40, 50]))}</c:numLit></c:val></c:ser>
          </c:barChart></c:plotArea></c:chart></c:chartSpace>"""
        archive(file, MAIN, {**PARTS, CHART: xml})
        return run("read", file, status=status)

    # Reproduce the sparse cache written by python-pptx for two cities with
    # the same name in different states. Parent indexes mark group starts.
    cities = points(enumerate(["Portland", "Salem", "Seattle", "Portland", "Augusta"]))
    states = points([(0, "Oregon"), (2, "Washington"), (3, "Maine")])
    regions = points([(0, "West"), (3, "East")])
    cache = f"""<c:multiLvlStrCache><c:ptCount val="5"/>
        <c:lvl>{cities}</c:lvl><c:lvl>{states}</c:lvl><c:lvl>{regions}</c:lvl>
        </c:multiLvlStrCache>"""
    data = f"<c:multiLvlStrRef><c:f>Private!$A$2:$C$6</c:f>{cache}</c:multiLvlStrRef>"
    report = read(data)
    assert not report["issues"] and "Private" not in str(report)
    categories, values = report["blocks"][:10], report["blocks"][10:]
    assert [b["text"] for b in values] == ["20", "10", "30", "40", "50"]
    assert all(b["field"] == "val" and "category_level" not in b for b in values)
    levels = {}
    for block in categories:
        level, point = block["category_level"], block["point"]
        assert block["field"] == "cat" and block["confidence"] == 55
        assert block["slide"] == block["chart"] == block["series"] == 1
        assert block["location"] == (
            f"{CHART}#c:ser[1]/c:cat/c:multiLvlStrRef/c:multiLvlStrCache/c:lvl[{level}]/c:pt[@idx='{point}']"
        )
        levels.setdefault(level, {})[point] = block["text"]
    assert list(levels) == [1, 2, 3]
    assert levels[3] == {0: "West", 3: "East"}
    # Compare with python-pptx Categories.flattened_labels for this chart.
    assert [
        tuple(level[max(i for i in level if i <= point)] for level in reversed(levels.values()))
        for point in levels[1]
    ] == [
        ("West", "Oregon", "Portland"),
        ("West", "Oregon", "Salem"),
        ("West", "Washington", "Seattle"),
        ("East", "Maine", "Portland"),
        ("East", "Maine", "Augusta"),
    ]

    sparse = data.replace('val="5"', 'val="4294967295"').replace('idx="4"', 'idx="4294967294"')
    assert read(sparse)["blocks"][4]["point"] == 4294967294
    for incomplete in [data.replace(cache, ""), data.replace(states, ""), data.replace("Seattle", "")]:
        report = read(incomplete, status=1)
        assert report["issues"] == ["slide 1 chart 1 has missing or unsupported series data"]
        assert report["blocks"][-1]["text"] == "50"
    for invalid in [
        data.replace('idx="2"', 'idx="01"', 1),
        data.replace('idx="0"', 'idx="-1"', 1),
        data.replace('idx="4"', 'idx="4294967296"'),
        data.replace(cache, cache * 2),
        data * 2,
        data + "<c:strLit/>",
    ]:
        read(invalid, status=2)


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        check(Path(tmp) / "regions.pptx")
    print("PPTX chart category levels, sparse indexes and malformed caches passed")
