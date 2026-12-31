# Snapshot consistency on a changing list

Run this optional correctness check from the repository root. Use a non-root account, Python 3.12 with venv support, Node.js 22+ and sandboxed Chromium. The renderer uses `/usr/bin/chromium` when available. Set `CHROMIUM_PATH` to another trusted Chromium executable if needed.

```sh
npm ci --prefix renderer --ignore-scripts
python3 -m venv /tmp/spider-ticker
/tmp/spider-ticker/bin/python -m pip install 'Scrapling==0.5.4'
/tmp/spider-ticker/bin/python -B benchmarks/ticker/check.py
```

In the [recorded check](results.txt), Spider 0.21 and Playwright each returned consistent text and attributes in all ten rounds. Scrapling did the same on saved HTML.

The [local ticker](../../scripts/browser_collections.py) updates 100 cells together every 5 ms. Each update writes the same generation number to every cell's text and `data-tick` attribute. Playwright supplies the fixture directly to an offline Chromium context. No site or native Spider binary is required.

Each of ten rounds runs two Spider browser actions, two Playwright locator reads and one HTML capture on the same live page. Scrapling parses that capture in memory. The check evaluates each list independently because two live reads can legitimately see different updates. The saved DOM has a single generation, so its text and attributes must also match each other.

A consistent list contains 100 copies of one numeric generation. Each of the six series must score 10/10 and see more than one generation across rounds. The command exits nonzero on a failed check. This fixture tests list consistency during updates. It measures neither speed nor freshness on other sites.
