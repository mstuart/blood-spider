# Read saved documents and infer a schema

The optional `spider_extract` CLI reads local files. Use it to extract text from a PDF or Office file, read multilingual prose, query HTML or XML, or turn discovered records into a Spider schema. Every command prints JSON.

## Install the readers

From a source checkout on Linux with Python 3.11 or newer, create a virtual environment and install the pinned wheels.

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install --only-binary=:all: -r spider_extract/requirements.txt
python3 -m spider_extract read examples/documents/catalog.html
```

Only `structured` on HTML and `suggest` need the [native CLI](pages/start.md). They use the checkout's `spider` executable. Pass `--spider PATH` to select another trusted build. From the checkout, `python3 scripts/documents.py ./spider` checks all readers, including temporary PDF, DOCX, XLSX and PPTX fixtures.

## Select values from HTML and XML

```sh
python3 -m spider_extract query examples/documents/catalog.html \
  --css 'article:has(> span[content]) a[href^="/"]' --attr href
python3 -m spider_extract query examples/documents/feed.xml \
  --xml --xpath 'sum(//default:item/@boxes)'
```

The first command returns `["/paper","/pen"]`. The second totals the boxes and returns `7.0`. Use `--xml` for strict XML parsing. Root namespace declarations supply the prefixes, with `default` for a default namespace.

- XPath uses lxml's XPath 1.0 engine. Unions, axes, predicates, text nodes and scalar functions work with the same result types as [spider xpath](xpath.md). A node set returns an array of XPath string values, with prefix and URI pairs for namespace nodes. Scalar results retain their JSON types, with strings for nonfinite numbers.
- CSS uses cssselect2 on the static tree. Try `:has()`, `:where()`, `:is()`, `:nth-child(2 of .card)`, sibling combinators and case-insensitive attribute selectors. Use `--attr NAME` to read attributes and skip elements missing that attribute. Otherwise, each element contributes its XPath string value. Pseudo-elements are rejected. State such as hover is unavailable. Browser layout and JavaScript have no effect.

For an XML attribute declared as `p:sku`, use `--xml --css 'item[p|sku]' --attr p:sku` with `p` declared on the document root. You can also use an expanded name such as `--attr '{urn:parts}sku'`. The `xml` prefix is built in. Unprefixed attributes such as `sku` select only attributes without a namespace.

Supply trusted expressions. These backends are separate from [native queries](query.md) and schema selectors. A valid expression here may exceed the native subset.

## Read text and metadata

Replace the filenames below with local documents.

```sh
python3 -m spider_extract read manual.pdf
python3 -m spider_extract read minutes.docx
python3 -m spider_extract read orders.xlsx
python3 -m spider_extract read slides.pptx
```

Read `text` for the joined body, `blocks` for individual passages, `metadata` for declared fields and `evidence` for the source of each metadata value. Inspect `issues` even when part of the document was readable.

| File        | Text and location                                                                                         | Limits of interpretation                                                                                                      |
| ----------- | --------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------- |
| HTML or HTM | Static text blocks with an element XPath                                                                  | Skips scripts, navigation and common hidden regions. External CSS is unavailable.                                             |
| PDF         | Text operators grouped by one-based page, plus PDF Info fields                                            | Encrypted PDFs are rejected. [OCR](#read-scanned-pdf-pages) is opt-in. Empty pages and form widgets raise review issues.      |
| DOCX        | Body paragraphs and tables with [formatted values](#read-formatted-values-in-word), then referenced notes | Maps nonbreaking hyphens to `-` and positioned tabs to tab characters. Omits separate headers, footers and comments.          |
| XLSX        | Stored cells in workbook sheet order with sheet name, part path and cell address                          | Dates can appear as serial numbers. Check [cached formula results](#check-cached-formula-results-in-excel) before using them. |
| PPTX        | Drawing paragraphs and chart data in presentation order, with slide number and part path                  | Shape order can differ from visual reading order. Speaker notes require `--speaker-notes`.                                    |

For PDFs, check glyphs and column order against the original page. Some viewers draw form field values separately from page text. The reader flags pages with form widgets and leaves the form dictionaries out of the report.

For DOCX files with tracked edits, the reader keeps inserted and moved-to runs. It skips text, breaks, tabs, text boxes, and note references inside `w:del` and `w:moveFrom`. Paragraph locations still count skipped paragraphs in the XML.

In Word tables, the reader keeps inserted rows and cells. It skips rows marked with `w:trPr/w:del` and cells marked with `w:tcPr/w:cellDel`, including their nested tables and note references. Table numbers, row and column positions, and merge spans follow the stored grid. If Word marks the second cell of a three-column row for deletion, the last cell still has `column: 3`.

The DOCX reader appends footnotes and then endnotes in each part's XML order. A note block includes its kind in `note`, the stored `note_id` and the first referring body paragraph's location in `reference`. The ID can differ from the displayed number. Repeated references add one copy of the note. The reader skips separators and unreferenced notes. A missing or empty note in an otherwise valid part raises a review issue. Missing, ambiguous or external note relationships fail the read.

For DOCX and PPTX tables, each paragraph in a standard table cell includes one-based `table`, `row`, and `column` positions within its XML part. Empty cells advance the column without adding a block. Multiple paragraphs can share a position. Nested tables receive their own table number. Word rows and cells inside content controls count toward the grid.

Use `row_span` and `column_span` to see which values a merged label covers. For example, if **West** covers rows 1 through 3 and columns 2 and 3, its block has `row: 1`, `column: 2`, `row_span: 3`, and `column_span: 2`. Each span defaults to 1 when absent. The reader reports the label once. If another cell in the merge stores text, its block keeps its own position and has `merge_continuation: true`. Check `issues` because the rendered table may hide that text.

Word spans use `w:gridSpan` and `w:vMerge`. The reader skips legacy `w:hMerge` formatting. A vertical continuation must match the columns above it. In PowerPoint, the merge flags must agree with the spans in the table grid. Inconsistent merges fail the read.

The XLSX reader returns cells in worksheet tab order. Standalone chart sheets count toward the 256-sheet limit and contribute no text.

Missing row and cell references advance from the previous position, starting at A1. Blank rows and cells still count. An empty inline string, including one saved by openpyxl without an `<is>` element, reserves its column and produces no text block. The reader decodes Office string escapes in inline strings, shared strings and cached text results. For example, `_x000D_` represents a carriage return and `_x005F_x000D_` represents the literal text `_x000D_`.

Use `merged_range` to see which rows or columns a spreadsheet label covers. For example, if **Orders** spans B1 and C1, its block has `cell: "B1"` and `merged_range: "B1:C1"`. An ordinary blank C1 leaves B1 without a `merged_range`. Blank cells add no blocks in either case.

Check `issues` for stored values outside the top-left cell of a merge. The reader keeps those values at their own addresses and flags them because a spreadsheet app may hide them. Each worksheet allows up to 10,000 merge declarations. The reader rejects overlapping or invalid ranges and ignores single-cell merges.

For PPTX, chart blocks follow the slide's paragraphs. The `chart` number starts at 1 per slide and `series` starts at 1 per chart. Use `field` to distinguish series names (`tx`), categories (`cat`), values (`val`), coordinates (`xVal`, `yVal`) and bubble sizes (`bubbleSize`). Pair categories with values by their zero-based `point` index within a series. Indexes can have gaps. Each series can repeat its categories. The reader uses classic DrawingML chart literals and caches. It never opens a linked or embedded workbook. Caches can be stale and contain points hidden in the rendered chart. Missing caches and unsupported series data can raise review issues.

For a chart with grouped categories, each cached `cat` block includes a one-based `category_level`. Level 1 holds the individual labels. Higher levels hold groups, starting with the nearest parent. Each group's `point` marks its first member. For each value, find the group at each level in the same series with the highest `point` less than or equal to the value's index.

For example, a chart can label points 0 and 3 as **Portland**. If level 2 has **Oregon** at 0, **Washington** at 2, and **Maine** at 3, the first Portland belongs to Oregon and the second to Maine. Spider emits each stored group label once per series. Check `issues` for missing caches or empty levels before assigning groups.

Office support covers transitional Office Open XML with UTF-8 XML parts. The reader looks for properties such as title, author and date in `docProps/core.xml`. Spreadsheet cells retain leading and trailing spaces. Duplicate addresses in a sheet fail the read. Hidden sheets and slides can contribute text. Keep the report private. Legacy binary Office formats and password-protected packages are unsupported.

### Read formatted values in Word

A [Word table](../benchmarks/office_values/README.md#word-table-values) can store `101±1mm` as two pieces of text separated by a Symbol font character. Dropping the sign would turn the tolerance into `1011mm`. The DOCX reader decodes selected `w:sym` characters in the Symbol font, including `±`, `°`, `≤`, and `×`.

For an unknown font or code in `w:sym`, Spider inserts `[unsupported symbol]` in place of the character. It sets the paragraph's `confidence` to 35, adds its location to `issues`, and exits with code 1. Check that location in the original document before using the value.

Spider also reads superscript and subscript formatting applied directly to a text run (`w:vertAlign`). It uses Unicode for digits, plus and minus signs, equals signs, and parentheses, as in `10⁻¹ m²` and `CH₄`. For other text, it groups the characters in braces, as in `x_{i+1}` or `x^{n}`. Formatting inherited from a style can still appear as ordinary text. [Office Math equations](#check-equations-in-word-documents) use separate rules.

### Check equations in Word documents

A Word table can store the range **10 ≤ x ≤ 15** as an Office Math equation and **kg** as ordinary text. The DOCX reader keeps both in one block, such as `10≤x≤15 kg`. Check the block's `location` and table coordinates to find the original value. Equations also stay in place in body paragraphs and referenced notes.

Spider reads equation text, simple fractions, subscripts and superscripts. For example, it writes one eighth as `(1/8)`, a subscript as `x_{i}` and a squared sum as `(a+b)^{2}`. It keeps the stored symbols and uses parentheses to show grouping. It doesn't evaluate expressions or preserve typography.

If an equation contains an unsupported layout, Spider replaces the entire equation with `[unsupported equation]`, keeps the surrounding text and adds the paragraph location to `issues`. The command exits with code `1`. Review the original before using the result. Examples include matrices, radicals and stacked pairs without a fraction bar. The reader also flags missing operands and nesting beyond eight levels. This check applies to Office Math in Word paragraphs. It can't detect equations saved as pictures.

See the [Word table comparison](../benchmarks/docx_equations.md) to check quantities and ranges with Spider, Pandoc and python-docx.

### Check cached formula results in Excel

An XLSX file can store a placeholder zero until a spreadsheet application recalculates the workbook. Check each cell's `reason` in `blocks`, even when `issues` is empty. Spider reads the saved result without recalculating the formula.

In the [Excel comparison](../benchmarks/office_values/README.md#excel-formula-results), only `Orders!A4` contains the array formula for `A4:C5`. All six cells store zeros. Compare the result in `B4` with two literal zeros outside the range.

| Cell         | `text` | `confidence` | `reason`                                       |
| ------------ | ------ | -----------: | ---------------------------------------------- |
| `Orders!B4`  | `"0"`  |           55 | `Cached formula result may be stale`           |
| `Orders!D4`  | `"0"`  |           85 | `Stored cell value without display formatting` |
| `Control!B4` | `"0"`  |           85 | `Stored cell value without display formatting` |

The same warning applies to ordinary formulas and every stored result in a declared array range. If you need current values, recalculate and save the workbook in a trusted spreadsheet application before reading it again. Spider still labels the results as cached.

If a formula cell lacks a saved result or a cell contains an error, Spider skips the value and records the location in `issues`. Spider skips absent cells within an array. It accepts up to 10,000 array ranges per worksheet and rejects overlapping or invalid ranges, including a formula outside the top-left cell of its declared range.

### Read scanned PDF pages

Use `--ocr` to try local English optical character recognition (OCR) on PDF pages with no extractable text. The reader keeps the original page order and skips OCR whenever it finds nonblank text, even if the only text is a page number. Check such pages manually for text in images.

On Linux, install Poppler's `pdftoppm`, Tesseract, and the English language data. On Debian or Ubuntu, an administrator can install them with the following command.

```sh
sudo apt-get install poppler-utils tesseract-ocr tesseract-ocr-eng
```

Run the reader as a regular user with permission to read the PDF, execute both tools on a trusted `PATH`, and write temporary files. To check the installation, confirm that `tesseract --list-langs` includes `eng`. The tools are optional for all other reads.

```sh
python3 -m spider_extract read "scanned dispatch.pdf" --ocr
```

Look for `via: "PDF OCR"` in `blocks`. The `location` identifies the page, such as `page[2]`. Compare recognized amounts, names, and identifiers with the original. OCR blocks score 35 compared with 65 for native PDF text. Both scores are heuristics.

Each page without native text adds an entry to `issues` and the report exits with code 1, even when OCR finds text. The entry distinguishes recognized text, no recognized text, missing tools, failed commands, timeouts, and skipped pages. A page with no recognized text may still contain content. If Tesseract fails, check its English language data and execute permissions.

The reader tries up to 8 pages per PDF. Poppler renders each page's crop box in grayscale with annotations hidden, up to 2,048 pixels per side. Tesseract runs with one OpenMP thread and may return up to 64 KiB per page. If either tool reaches a lower system file size limit, the reader discards the page's OCR output and reports the limit in `issues`.

Each command has a 4-second timeout. OCR shares an 8-second elapsed time budget starting when PDF parsing begins. The [document limits](#exit-codes-and-resource-limits) still apply.

To test the installed tools on a generated scan, run `python3 scripts/documents.py ./spider --test-ocr` from the checkout. The standard reader checks use simulated OCR tools.

### Include private speaker notes

PowerPoint speaker notes can contain information the presenter never showed. To include them in both `text` and `blocks`, request them explicitly for a PPTX file.

```sh
python3 -m spider_extract read slides.pptx --speaker-notes
```

Notes follow each slide's text and charts. Filter blocks by `note == "speaker"` and use `slide` for the one-based presentation position. The `location` points into the linked notes part, for example `ppt/notesSlides/notesSlide3.xml#a:p[2]`. Part numbers can differ from presentation order.

The reader follows at most one internal notes relationship per slide and reads only the body placeholder. It skips blank notes, dates, footers, slide numbers, other text boxes and unreferenced notes pages. A missing target, external link to a notes part, ambiguous placeholder or notes page shared across slides fails the read. Notes share the existing archive, text and block limits.

## Read a multilingual article

```sh
python3 -m spider_extract article examples/documents/harbor.html
```

The [Japanese announcement](../examples/documents/harbor.html) yields two paragraphs, the title 夜の便を増発 and the author 中村 花. The reader keeps 西埠頭 joined to the surrounding sentence and skips the advertising block.

The reader counts Unicode letters, gives extra weight to scripts such as Han, kana and Thai, and checks punctuation including `。`, `؟` and `।`. It favors article and main regions and recognizable story containers. Once a region has enough prose, the reader can keep short paragraphs and subheadings within it. It skips pronunciation glosses in ruby markup and filters common navigation and promotion labels in several languages. It reports the applicable `lang` declaration when present. It does not guess a language or translate text. Two similarly scored regions can leave the body empty with a review issue. Short posts, split stories, captions and lists can be missed. The [multilingual comparison](../benchmarks/field/multilingual.md) measures retained and unwanted passages on previously reviewed pages. Compare the [native article reader](articles.md) for additional metadata sources and crawl support.

## Read structured records

```sh
python3 -m spider_extract structured examples/documents/catalog.html
python3 -m spider_extract structured examples/documents/shipments.csv
```

HTML combines [discovery](discover.md) for products, articles, listings and table rows with a separate [JSON-LD report](jsonld.md) at `jsonld`. The catalog contains two products and a publisher object. Inspect each discovered item's `evidence` for the field, location, method, confidence and reason. Different sources can describe the same entity. URLs are untrusted data.

CSV, JSON and JSONL reports store records in `items[].value`, with evidence keyed by top-level field. CSV requires a unique, nonempty header and rectangular rows. Positions count logical records, including the header, and columns from one. JSON accepts one object or an array of objects. JSONL accepts one object per nonblank line and counts physical lines from one. Duplicate JSON keys and nonfinite numbers fail. For JSON and JSONL files, the reader also rejects decimals that would change value when written back through a Python float. Use strings for values whose precise spelling matters. JSON paths use JSON Pointer escaping. Prefixes such as `line[3]` identify the record.

### Interpret confidence

Scores from 0 to 100 rank extraction evidence. They are heuristic and do not establish factual accuracy. For example, the catalog's explicit price receives 90 while its heading-derived name receives 55. Conflicting discovery candidates marked ambiguous score 0. A CSV or JSON field scores 95 for a direct mapping. A stored spreadsheet cell scores 85 and a formula cache scores 55. Article blocks start at 45 and gain 20 for a semantic region, 15 for sentence punctuation and 10 for sufficient weighted length. These scores have no effect on Spider's [adaptive matching](adaptive.md) thresholds.

## Infer a schema and check drift

Use the included [catalog](../examples/documents/catalog.html) to generate a schema and extract the two products offline. Run both command blocks in the same shell.

```sh
dir=$(mktemp -d)
python3 -m spider_extract suggest examples/documents/catalog.html > "$dir/catalog.json" &&
  ./spider extract examples/documents/catalog.html --schema "$dir/catalog.json"
```

Expect keys `PT-01` and `PT-02` with prices `4.50` and `2.25`. The command considers at least two sibling records of the same kind from repeated cards, microdata or a table. It keeps common fields, requires a name and another field, and tries unique SKU, URL and name keys in that order. Values stay as text. Spider runs the proposed schema against the same saved bytes and checks every row and field against discovery. A failed comparison, incompatible grouping or insufficient evidence yields `null` and exit code 1.

Inspect the generated schema before saving a baseline. A successful replay on one page cannot establish that a field is stable. Review omitted fields, add [types and independent witnesses](pages/api.md#extraction-contracts), and test other layouts. After review, record a baseline and verify it against the same catalog.

```sh
./spider record examples/documents/catalog.html --schema "$dir/catalog.json" --output "$dir/baseline.json" &&
  ./spider test "$dir/baseline.json" --against examples/documents/catalog.html
```

Expect `{"ok":true,"changes":[]}`. To check for drift later, point `--against` at a new copy of the page. Inspect candidates and conflicts before enabling [automatic recovery](pages/guide.md#accept-a-replacement-automatically). Schema inference leaves existing baselines untouched.

## Exit codes and resource limits

- Exit 0 means a result, including a scalar `false` or `0`.
- Exit 1 means no match, no eligible schema, or a report with issues. Inspect the JSON.
- Exit 2 means invalid input, unsupported options, a resource limit or an operational failure.

Use regular local files. A fatal HTML parser limit rejects the entire input, even if part of the page was readable. Text inputs must be UTF-8 and at most 2 MiB. PDF and Office inputs may reach 16 MiB. A parser worker has 512 MiB of address space, 10 CPU seconds and 15 seconds of elapsed time. Each native subprocess has a four-second timeout. These limits do not sandbox parser code. Keep parser dependencies updated and use an isolated account for untrusted files.

Each HTML or XML tree is limited to 100,000 nodes. Selectors may reach 8 KiB. Results allow 10,000 matches, blocks or records, 40,000 top-level fields for structured files, 2 MiB of extracted document text and 8 MiB of serialized JSON. The native discovery and JSON-LD limits also apply. Page, sheet, slide and chart counts may each reach 256. PDF pages allow up to 10,000 annotations each.

Office archives allow up to 2,048 members, 8 MiB per member, 32 MiB expanded and a 200:1 compression ratio per member. The reader checks names, rejects duplicates, reads selected parts in memory and follows only internal package references. XML DTDs are rejected and entity resolution is disabled. The CLI never retrieves linked content, evaluates formulas or runs macros. HTML discovery and schema checks use temporary files in a private directory.
