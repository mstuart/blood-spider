# When a label disappears and comes back

An approved layout can omit a label that used to identify a field. If the same selector later points to **Tax** instead of **Total**, should a scraper still publish the number? The [29 checks](run.py) treat it as a wrong field even though the value still parses.

The two executables read the same 0.58 memory files. The pages cover preceding text, accessible names and fieldset legends. They include approved alternatives, missing labels, changed labels and two legitimate product-name changes. An lxml 6.1.1 lookup by the latest class serves as a simple selector control. It does not implement memory or recovery.

| Reader | Correct returns / 20 | Wrong returns / 9 | Valid fields withheld | Wrong fields withheld |
| --- | ---: | ---: | ---: | ---: |
| lxml, latest class | 10 | 3 | 10 | 6 |
| Spider 0.58, default | 10 | 3 | 10 | 6 |
| Spider 0.59, default | 9 | 0 | 11 | 9 |
| Spider 0.58, recovery at 75 | 20 | 9 | 0 | 0 |
| Spider 0.59, recovery at 75 | 18 | 3 | 2 | 6 |

The [saved results](results.json) count only values that reached the output. A proposed candidate still needs review. With the default policy, 0.59 withheld one more valid field because a product name changed from Maple desk to Oak chair. At a threshold of 75 it withheld both valid product changes, yet accepted three wrong fields where every saved selector had disappeared and only the identity marker remained.

These are targeted examples. Choose a threshold on your own reviewed pages. Read [how memory handles disagreements](../../docs/memory.md#how-spider-resolves-disagreements) before enabling automatic recovery.

## Reproduce

Verify the recorded fixtures and scores with Python 3.12. To measure both versions, supply lxml and trusted executables in version order in a fresh checkout.

```sh
d=benchmarks/memory_labels
python3 -IBS "$d/test.py"
python3 -IBS "$d/run.py" --verify
python3 -IB "$d/run.py" /path/to/spider-0.58 /path/to/spider-0.59 --output labels.json
```
