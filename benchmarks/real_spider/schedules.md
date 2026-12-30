# When a schedule moves

How many times could a calendar importer publish without review? Each of the [16 local pages](../schedules.py) contains a single conference talk with one known start time. We froze these cases before running Spider 0.3.0. They became regression cases during development of 0.4.0. See the [rail departure test](departures.md) for pages held back from the 0.4.0 matcher.

| Implementation | Correct | Wrong | Missing |
| --- | ---: | ---: | ---: |
| Spider 0.4.0 with recovery | 12 | 0 | 4 |
| Spider 0.3.0 with recovery | 4 | 0 | 12 |
| Spider 0.2.0 with recovery | 6 | 3 | 7 |
| Scrapling 0.5.4 adaptive CSS | 6 | 6 | 4 |
| Scrapling 0.5.4 direct CSS | 3 | 6 | 7 |

Spider 0.4.0 returned eight more correct times than 0.3.0, with zero incorrect times in either run. Four fields still need review. In one of them, the start and end times appear without a label. Scrapling's adaptive lookup supplied three additional correct times over direct CSS. All six of its wrong times came from successful CSS lookups. For example, a page moved the original class to the session's end time. The class still matched, so Scrapling didn't try to relocate the start.

## Compare each change

The columns show the time the program returned. A dash means the field was empty. Bold times are incorrect. The date is October 9, 2026 for every returned and expected time.

| Case | Expected | Spider 0.4 | Spider 0.3 | Spider 0.2 | Scrapling adaptive | Scrapling direct |
| --- | --- | --- | --- | --- | --- | --- |
| rescheduled | 11:30 | 11:30 | 11:30 | 11:30 | 11:30 | 11:30 |
| extra wrapper | 13:30 | 13:30 | 13:30 | 13:30 | 13:30 | 13:30 |
| new class | 12:15 | 12:15 | 12:15 | 12:15 | 12:15 | — |
| new grid | 09:45 | — | — | 09:45 | — | — |
| class on parent | 14:00 | 14:00 | — | 14:00 | — | — |
| end first | 11:15 | 11:15 | 11:15 | 11:15 | 11:15 | — |
| plain range | 15:10 | — | — | — | — | — |
| doors first | 10:30 | 10:30 | — | — | 10:30 | — |
| old start struck | 11:00 | 11:00 | — | — | **10:00** | **10:00** |
| mobile copy | 09:00 | 09:00 | — | — | 09:00 | 09:00 |
| hidden old card | 14:45 | 14:45 | — | **10:00** | **10:00** | **10:00** |
| class now end | 09:20 | 09:20 | — | — | **10:20** | **10:20** |
| doors use old class | 10:15 | 10:15 | — | — | **10:00** | **10:00** |
| related session | 16:00 | 16:00 | — | **10:00** | **10:00** | **10:00** |
| stale microdata | 12:00 | — | — | **10:00** | **10:00** | **10:00** |
| previous day | 10:40 | — | — | — | — | — |

## What the clients did

Both clients read the same original HTML and revisions. Each selected the `article` with the expected `data-talk` identity and read `datetime` from `.session-start` with no second selector. We counted a missing attribute or a withheld field as missing and compared every emitted timestamp with the fixture's answer.

- Spider recorded a snapshot with each binary and ran `extract --baseline … --recover-at 75`. It checks the previous element even if the original selector still works. Version 0.4.0 can exclude inactive elements and reconcile a narrow case of identical mobile and desktop copies. Conflicting values still require review.
- The [Scrapling driver](../scrapling_schedules.py) used a new SQLite store per case, saved the baseline selector with `auto_save=True` and requested `adaptive=True` on the revision. It kept Scrapling's default 40% relocation threshold. We read the first match's attribute, as a simple scalar extractor would. The direct control ran without a saved selector.
- The driver counted calls to `Selector.relocate`. Scrapling attempted relocation on six CSS misses and accepted three. Ten lookups hit the original class, including one where the class had moved to a parent without a timestamp.

These scores are specific to this task. Spider's confidence scale and Scrapling's relocation percentage use different evidence. A custom Scrapling validator could reject stale direct hits, and a different schema could improve Spider's coverage. These static pages share one template and omit JavaScript, browser visibility and network traffic.

## Reproduce

Use the [0.4.0](https://github.com/mstuart/blood-spider/releases/tag/v0.4.0) driver and binary. Extract the [0.2.0](https://github.com/mstuart/blood-spider/releases/tag/v0.2.0) and [0.3.0](https://github.com/mstuart/blood-spider/releases/tag/v0.3.0) binaries separately. From the repository root, use Python 3.12.

```sh
python3 -m venv benchmarks/.venv
. benchmarks/.venv/bin/activate
python -m pip install -r benchmarks/real_spider/requirements.txt
python benchmarks/schedules.py ./spider-0.2.0 ./spider-0.3.0 ./spider
python benchmarks/scrapling_schedules.py
```

Once dependencies are installed, both commands run offline. The results include the expected and observed timestamp for each case. The Scrapling warnings about scores below 40% correspond to unresolved lookups.
