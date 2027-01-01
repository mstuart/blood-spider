# Check quantities and ranges in Word tables

The [comparison script](../scripts/document_equations.py) creates a temporary DOCX table with 12 rows of shipping data. Each row has a route label, a quantity written as an Office Math equation, a range split between an equation and an ordinary unit, and a plain-text control. The first row contains **Lane-1**, **826**, **101 ≤ x ≤ 211 kg** and **501**.

## Results

Each column counts exact matches out of 12 after removing whitespace. The script checks the route and row order separately. A missing cell or a cell containing only `kg` counts as a miss.

| Reader | Quantities | Ranges with units | Plain-text controls |
| --- | ---: | ---: | ---: |
| Spider 0.42.0 | 0 | 0 | 12 |
| Spider 0.43.0 | 12 | 12 | 12 |
| Pandoc 3.1.11.1 | 12 | 12 | 12 |
| python-docx 1.2.0 | 0 | 0 | 12 |

Spider 0.42.0 exited successfully and reported no issues even though the quantities disappeared and the ranges became `kg`. The comparison reads Spider's blocks by table position, Pandoc's plain-text rows and python-docx's `cell.text`. It covers one synthetic table design. It doesn't measure general equation fidelity or visual layout.

## Reproduce the check

From the checkout with the [document readers installed](../docs/documents.md#install-the-readers), run the test for Spider alone.

```sh
python3 -B scripts/document_equations.py
```

To compare all four readers, put Pandoc on `PATH`, supply a Python executable with python-docx installed and point `--previous` at a trusted earlier Spider checkout. Both Spider versions run under the active Python interpreter. All readers get the same temporary file.

```sh
python3 -B scripts/document_equations.py --previous ../spider-0.42.0 --peers-python ../docx-env/bin/python
```

Separate Spider tests in the script check fractions, subscripts, superscripts, edits, referenced notes, unsupported layouts and the block limit. See [how to review equations](../docs/documents.md#check-equations-in-word-documents) for the output notation.
