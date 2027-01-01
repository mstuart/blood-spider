# Check technical values in Word and Excel

Spider 0.54.0 and Pandoc preserved all 36 formatted values in a generated Word table. In a separate Excel workbook, Spider 0.54.0 identified all 9 cached array results, up from 2 in 0.53.0. Both versions returned the same spreadsheet text.

The [runner](run.py) gives each reader of a format the same temporary file. The [saved report](results.json) records each observation. These two synthetic files test specific formatting and caching rules. They don't measure how often those cases occur in other documents.

## Word table values

For the first sample, Spider 0.54.0 and Pandoc returned `10⁻¹ m²`, `CH₄`, and `101±1mm`. Spider 0.53.0 and python-docx's `cell.text` returned `10-1 m2`, `CH4`, and `1011mm`. All four returned `201` for the plain control.

| Reader and output | Scale | Compound | Tolerance | Plain control |
| --- | ---: | ---: | ---: | ---: |
| Spider 0.53.0 table blocks | 0/12 | 0/12 | 0/12 | 12/12 |
| Spider 0.54.0 table blocks | 12/12 | 12/12 | 12/12 | 12/12 |
| Pandoc 3.1.11.1 `-t plain --wrap=none` | 12/12 | 12/12 | 12/12 | 12/12 |
| python-docx 1.2.0 `cell.text` | 0/12 | 0/12 | 0/12 | 12/12 |

The writer applies superscript and subscript directly to text runs and inserts `±` as a Symbol font character in `w:sym`. Positive exponents include a plus sign. Each value earns one point for an exact Unicode match after removing whitespace. The runner checks headers, row labels, and positions separately.

The test compares text outputs only. It doesn't inspect python-docx's run properties or compare visual layout. See [how Spider reads formatted Word values](../../docs/documents.md#read-formatted-values-in-word) for supported characters and review warnings.

## Excel formula results

XlsxWriter stores six placeholder zeros in `Orders!A4:C5` and three supplied results in `Orders!A7:C7`. Only the first cell of each range contains the formula. Spider 0.53.0 treated the other seven values as literals. Spider 0.54.0 labels them as cached, including the supplied results `16` and `18`. The zeros in `Orders!D4` and `Control!B4` remain literals in both versions.

| Reader | Array results | Ordinary formula | Literals |
| --- | ---: | ---: | ---: |
| Spider 0.53.0 | 2/9 | 1/1 | 8/8 |
| Spider 0.54.0 | 9/9 | 1/1 | 8/8 |

A match requires the exact stored text, confidence, and reason at the correct sheet and address. [Cached results](../../docs/documents.md#check-cached-formula-results-in-excel) require confidence 55 and the stale-cache warning. Literals require confidence 85 and the stored-value explanation. A missing or duplicate cell invalidates a run.

The runner uses openpyxl 3.1.5 as an independent reference. It checks `array_formulae`, range membership, and values read with `data_only=True` against fixed answers. The benchmark doesn't score openpyxl on Spider's evidence fields. No reader recalculates formulas.

## Verify offline

From the repository root, run the tests and check a report using only Python 3.11 or later and the standard library.

```sh
d=benchmarks/office_values
python3 -IBS "$d/test.py"
python3 -IBS "$d/run.py" --verify "$d/results.json"
```

Verification recomputes the scores from saved observations and checks the report checksum, runner hash, recorded XML hashes, baseline source hash, and reference answers. It checks the format of the candidate source hash without reading a candidate checkout. Repeat the measurement to confirm the reader outputs.

## Repeat the comparison

On Linux, use Python 3.11 or later and put Pandoc 3.1.11.1 on `PATH`. Run from the Spider 0.54.0 checkout. Replace `../spider-0.53.0` with the path to a trusted 0.53.0 checkout. The benchmark tools and Spider readers use separate Python environments because they pin different lxml versions.

```sh
d=benchmarks/office_values
before=../spider-0.53.0
work=$(mktemp -d)
python3 -m venv "$work/tools"
python3 -m venv "$work/reader"
"$work/tools/bin/python" -m pip install -r "$d/requirements.txt"
"$work/reader/bin/python" -m pip install -r spider_extract/requirements.txt
"$work/tools/bin/python" -IB "$d/run.py" --before "$before" --after . \
  --spider-python "$work/reader/bin/python" --run "$work/repeat.json"
python3 -IBS "$d/run.py" --verify "$work/repeat.json"
cmp "$d/results.json" "$work/repeat.json"
```

If the reports match byte for byte, `cmp` exits with code 0 and prints nothing. Each measurement requires an unused output path. It records the package versions and the hashes of the Python reader sources and relevant XML parts. ZIP timestamps and temporary paths stay out of the report. Exact replay requires the same versions and source files.
