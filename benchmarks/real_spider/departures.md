# Reading a platform after a timetable changes

A departure board can show the old platform, the new platform and a connecting train on the same line. What would a passenger see if an importer published every integer Spider returned?

We wrote [18 cases](../departures.py) separately from the matcher, recorded the fixture's SHA-256 digest before evaluation and scored 0.3 and 0.4 after freezing the matching rules. The same pages now run as regression tests. These synthetic cases cover one layout. Their scores do not estimate accuracy on live rail sites.

## Count the emitted values

Each run has 12 valid platform numbers and six pages on which the field should stay empty. “Withheld” counts valid answers the importer would have to review. “Rejected” counts correctly suppressed invalid or ambiguous answers. All 18 unchanged control trips passed in each run.

| Version | Recovery | Witness | Correct | Withheld | Wrong | Rejected |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| All three | Off | Either | 2 | 10 | 0 | 6 |
| 0.3.0 | 75 | Either | 4 | 8 | 0 | 6 |
| 0.4.0 | 75 | No | 9 | 3 | 0 | 6 |
| 0.4.0 | 75 | Yes | 5 | 7 | 0 | 6 |
| 0.5.0 | 75 | No | 11 | 1 | 0 | 6 |
| 0.5.0 | 75 | Yes | 8 | 4 | 0 | 6 |

The control and target trips swap positions on every page. Each trip has a stable key. The control platform changes every time. A result with the wrong key, destination or control platform fails the run. The target uses `.bay` for an integer field. In the witness runs, `[data-role="platform"]` must independently resolve to the same element for a replacement.

In the hidden-copy case, the old platform 7 remains in a hidden section. The active platform is 6. Spider 0.4.0 with recovery finds 6. With a witness, it withholds the result because both elements still have the witness attribute. For a passenger alert, decide whether a missed update or an incorrect platform would cost more before changing that requirement.

Versions 0.6 through 0.10.1 made the same 72 decisions as 0.5 across these four settings. Version 0.5 excludes hidden copies when it counts witnesses. Without a witness it withholds just one valid update. These are repeat measurements on known pages. [See every expected and observed value](../departures.json).

## Reproduce

Keep the 0.5.0 binary at `./spider`. Extract the [0.3.0](https://github.com/mstuart/blood-spider/releases/tag/v0.3.0) and [0.4.0](https://github.com/mstuart/blood-spider/releases/tag/v0.4.0) binaries to separate folders. From the project root, run the comparison with Python 3.11 or later.

```sh
python3 benchmarks/departures.py ./v03/spider ./v04/spider ./spider > observed.json
python3 - <<'PY'
import json
from pathlib import Path
saved = json.loads(Path("benchmarks/departures.json").read_text())
observed = json.loads(Path("observed.json").read_text())
assert observed["fixture_sha256"] == saved["fixture_sha256"]
for version, cases in observed["runs"].items():
    assert cases == saved["runs"][version], version
PY
```

Each binary records its own baseline. The test uses local HTML and requires no network or additional Python packages. Use LF line endings for the fixture so its digest matches the saved result.
