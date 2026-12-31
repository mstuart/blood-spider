# Compare labels that contain markup

Use this local check to see whether a native XPath predicate matches a label split by inline elements. The [runner](run.py) builds three synthetic pages from eight links. It reverses their order and tests a subset to catch selectors that find the right value on the wrong element.

The runner compares **36 XPath selections** with both Chromium and lxml. It also checks **27 CSS selections** against Chromium. These are targeted examples. They cannot measure general XPath or CSS support.

## Results on these pages

The comparison used optimized builds, Chromium 156.0.8078.79 and lxml 6.2.1. Both reference engines agreed on all XPath selections. Spider 0.26 rejected the 30 expressions that needed descendant text or whitespace normalization. It returned the expected IDs on the six remaining selections.

| Build | Correct XPath | Rejected XPath | Correct CSS |
| --- | ---: | ---: | ---: |
| Spider 0.26.0 | 6 | 30 | 27 |
| Spider 0.28.0 | 36 | 0 | 27 |

## Repeat locally

Use Python 3.12 with lxml 6.2.1, Node.js 22 or newer, a local Chromium executable with a working sandbox and the [renderer dependencies](../../docs/browser.md). Run from the repository root. The browser uses an offline context with page scripts disabled.

```sh
npm ci --prefix renderer
python3.12 -m venv /tmp/spider-labels
py=/tmp/spider-labels/bin/python
"$py" -m pip install lxml==6.2.1
"$py" -I -B benchmarks/xpath_strings/run.py ./spider --chromium /usr/bin/chromium
```

Add `--before /path/to/earlier/spider` to check an older build against the same expectations. All native calls use `batch` to read saved HTML from standard input. Each selector projects element IDs, so a match requires both the correct elements and the correct order. For XPath, the runner stops if Chromium and lxml disagree. It counts exit code 2 with no frames as a rejection. Other subprocess failures, unexpected results or a rejected candidate selector fail the check.
