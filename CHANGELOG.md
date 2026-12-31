# Blood Spider 0.36.0

## Check how the Markdown reader performed on unfamiliar sites

[Compare text coverage on 4,611 sites](https://github.com/mstuart/blood-spider/blob/v0.36.0/benchmarks/regions/RESULTS.md). Spider 0.33 scored 0.7947 on site-averaged word F1. Trafilatura scored 0.8180. The largest differences were on difficult pages and those labeled as non-English.

## Check that a key still identifies the same row

When a site sorts a table, slot 1 can change from Boston to Miami. A price selector can still return a plausible number. Spider now checks explicit row headings against the saved keys. A unique heading that used to belong to another key blocks the non-key values. [See when Spider withholds a row](https://github.com/mstuart/blood-spider/blob/v0.36.0/docs/adaptive.md#detect-a-recycled-row-key) and why missing or shared headings still need review.

## Read scanned PDF pages

Run the [optional document reader](https://github.com/mstuart/blood-spider/blob/v0.36.0/docs/documents.md#read-scanned-pdf-pages) with `--ocr` to try local English recognition on pages without native text. Install Poppler and Tesseract first. A page with any native text skips recognition. Check each recognized block against the original. An OCR attempt returns exit code `1` for review, even when it finds text.

In Word and PowerPoint tables, check `row_span` and `column_span` for merged headings. If a continuation cell holds text, its block retains the physical location and Spider reports an issue.

## Read JSON-LD from an archive

Send JSON strings to `spider batch jsonld --type Offer`. A report can include both a usable offer and a broken script. [Check each page's issues](https://github.com/mstuart/blood-spider/blob/v0.36.0/docs/jsonld.md#read-several-saved-pages) before importing its records.

Use the [Python, Node.js and Rust methods](https://github.com/mstuart/blood-spider/blob/v0.36.0/docs/integrations.md#read-json-ld-from-several-saved-pages) to keep incomplete reports separate from verified matches.

For exact decimal digits and large identifiers, use `jsonldLines` in Node.js or `jsonld_lines` in Rust. These methods return the original reply text without line endings.

To resolve links across several batches, [open a link resolver](https://github.com/mstuart/blood-spider/blob/v0.36.0/docs/integrations.md#reuse-a-link-resolver) in Python, Node.js or Rust. Each page supplies its own base URL. Close the worker after the last batch to check the cumulative exit status.

## Compare HTTP connection reuse

Try [`--rolling-per-worker`](https://github.com/mstuart/blood-spider/blob/v0.36.0/docs/rolling.md#give-each-worker-a-connection) for large HTTP responses. Workers can reuse their own connections across depths. The [timing comparison](https://github.com/mstuart/blood-spider/blob/v0.36.0/benchmarks/scheduling/CONNECTIONS.md) includes small pages and slow responses where other settings can be faster.

## Select menu options by name

If a form regenerates option values, [match the displayed label](https://github.com/mstuart/blood-spider/blob/v0.36.0/docs/browser.md#select-by-label-or-position) or use a zero-based index. Browser plans and live sessions also support multiple labels or indices on a multi-select control.

## Match text after cleaning a page

Removing an element can leave two adjacent text fragments. [Native XPath](https://github.com/mstuart/blood-spider/blob/v0.36.0/docs/query.md#match-labels-split-across-elements) now treats them as one text node. Surviving comments and elements still separate text nodes.
