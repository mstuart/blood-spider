# Check technical values in Word and Excel

The [runner](run.py) writes one temporary DOCX table and one XLSX workbook. Every reader of a given format gets the same file. These small synthetic examples test particular formatting and caching rules. They give no estimate of how often these cases occur in other documents.

## How scoring works

The Word table has 12 samples. The first row contains `10⁻¹ m²`, `CH₄`, `101±1mm` and a plain `201`. Positive exponents carry an explicit plus sign. The writer applies superscript and subscript directly to runs and inserts the ± sign as a Symbol font character in `w:sym`. Each column earns one point per exact Unicode match after removing whitespace. The runner checks the header, row labels and positions separately. It reads Spider's table blocks, Pandoc's plain text with wrapping disabled and python-docx's `cell.text`.

XlsxWriter stores six placeholder zeros in `Orders!A4:C5` and three supplied results in `Orders!A7:C7`. Only the first cell of each range contains the formula. Controls include one ordinary formula and eight literals. The zeros at `Orders!D4` and `Control!B4` test whether a reader incorrectly extends an array to the next column or another sheet.

The runner checks openpyxl's `array_formulae`, range membership and stored values against a fixed answer for each sheet and address. A Spider match requires the exact stored text, confidence and reason. Array results and ordinary formula results both require confidence 55 and the stale-cache warning. Literals require confidence 85 and the stored-value explanation. No reader recalculates formulas. A missing or duplicate cell invalidates a run.

## Verify offline

From the repository root, run the tests and check a report using only Python 3.11 or later and the standard library.

```sh
d=benchmarks/office_values
python3 -IBS "$d/test.py"
python3 -IBS "$d/run.py" --verify "$d/results.json"
```

Verification checks the recorded reader identities, pinned baseline source hash, runner and fixture hashes, reference answers, observations, scores and report checksum. It recomputes the scores without invoking readers. Repeat the measurement below to check the observed outputs against the actual readers.

## Repeat the comparison

Use Linux, Pandoc 3.1.11.1 on `PATH` and two trusted Spider checkouts. Set `before` to the baseline checkout and run from the candidate checkout. Set `work` to an empty directory outside both checkouts. The benchmark tools and Spider readers use separate Python environments because they pin different lxml versions.

```sh
d=benchmarks/office_values
python3 -m venv "$work/tools"
python3 -m venv "$work/reader"
"$work/tools/bin/python" -m pip install -r "$d/requirements.txt"
"$work/reader/bin/python" -m pip install -r spider_extract/requirements.txt
"$work/tools/bin/python" -IB "$d/run.py" --before "$before" --after . \
  --spider-python "$work/reader/bin/python" --run "$work/repeat.json"
python3 -IBS "$d/run.py" --verify "$work/repeat.json"
cmp "$d/results.json" "$work/repeat.json"
```

Each measurement requires an unused output path. It records the package versions and the hashes of the Python reader sources and relevant XML parts. ZIP timestamps and temporary paths stay out of the report. Exact replay requires the same versions and source files.
