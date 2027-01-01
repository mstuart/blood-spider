# Does a numbered source listing survive extraction?

Use [the prose reader](../../docs/query.md) when you need to copy code from a file viewer. Check the rendered code block for missing spaces, blank lines and extra line numbers. A word match can miss all three problems.

## Six generated examples

[The saved comparison](numbered52.json) includes a standalone file preview, a listing between paragraphs, a file containing a Markdown fence and a syntax-highlighted version. Two controls put a listing inside navigation or replace the source with buttons. The controls must retain the article paragraphs and omit the widget.

| Markdown reader | Exact code out of 4 | Ordered words out of 6 | Controls passed out of 2 |
| --- | ---: | ---: | ---: |
| Spider 0.50 | 0 | 2 | 2 |
| Spider 0.52 | 3 | 5 | 2 |
| Trafilatura 2.4.0 | 0 | 1 | 1 |
| Trafilatura with links | 0 | 1 | 1 |

Spider 0.52 missed the highlighted example. Its first keyword sits inside a `span`. The other three examples each produced one parsed code block with the expected text, including the final line break. These examples share one table layout.

## What changes with highlighting?

In [the 0.53 replay](numbered53.json), Spider preserved all four code blocks, returned the words in order on all six pages and passed both exclusions. The highlighted example now keeps the three characters of `def` and the space that follows the span. Both Trafilatura settings returned the same scores as before. Use the 0.52 binary for `--before` and the 0.53 binary for `--after` to repeat this comparison.

## Check or repeat the run

From the repository root, verify the recorded text and scores with Python 3.11 or later.

```sh
d=benchmarks/numbered_code
python3 -IBS "$d/test.py"
python3 -IBS "$d/run.py" --verify "$d/numbered52.json"
```

For a fresh run, install [the pinned reader dependencies](../prose_tables/README.md) in an isolated Python environment. Choose a new output path. The runner feeds the same HTML to both Spider binaries and to Trafilatura with comments disabled. A replay repeats extraction and checks every observation, including the binary hashes.

```sh
python3 -IB "$d/run.py" --measure /tmp/listings.json --before ../spider-0.50 --after ./spider
python3 -IB "$d/run.py" --replay /tmp/listings.json --before ../spider-0.50 --after ./spider
```
