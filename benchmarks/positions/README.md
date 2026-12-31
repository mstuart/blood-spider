# XPath predicate order

The [fixture](../../scripts/xpath_positions.py) combines 47 expressions with two synthetic HTML pages. One page has several sibling lists. The other has a list inside an item. We compare the ordered ID strings returned by the native XPath engine with those from lxml for each expression and page. Empty matches must agree too.

| Reader | Matched lxml | Wrong values | Unsupported |
| --- | ---: | ---: | ---: |
| Spider 0.19 | 18 | 0 | 76 |
| Spider 0.20 | 94 | 0 | 0 |

The difference is coverage. The earlier release rejected predicates after a position. For example, `//li[1][@hidden]` asks whether the first item has a `hidden` attribute. The different expression `//li[@hidden][1]` picks the first hidden item. With more than one list each parent has its own position count.

These cases informed development. They exercise one sibling position in a step and a small set of filters and unions. They do not establish full XPath conformance. The [recorded comparison](results.json) includes the fixture hash, lxml version, both executable hashes and all expected and actual matches. A null prediction indicates that the process rejected the query. An empty array indicates that it accepted the query and found nothing.

## Repeat

From a source checkout, use a Python environment with lxml installed. Supply the paths to two trusted executables. The comparison calls the native `batch xpath` command with the same pair of pages for every query. It makes no network requests.

```sh
python3 -I -B benchmarks/positions/run.py /path/to/0.19/spider ./spider > comparison.json
python3 -I -B scripts/xpath_positions.py ./spider
python3 -I -B benchmarks/positions/verify.py
```

The first command writes fresh evidence. The second exits with an error if the current binary rejects a case or disagrees with lxml. The third recalculates the expected values and totals from the recorded comparison. CI also runs the [union comparison](../../scripts/union_xpath.py).
