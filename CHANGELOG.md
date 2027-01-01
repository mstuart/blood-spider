# Blood Spider 0.52.0

## Detect swapped table values

When a site changes column order, a price can still look like a valid number. [Check the row and column labels](https://github.com/mstuart/blood-spider/blob/v0.52.0/docs/adaptive.md#check-a-sortable-table) before approving the value. Spider now recognizes labels inside sort buttons and links. You can keep your existing 0.51 approvals.

On [120 decisions across ten test pages](https://github.com/mstuart/blood-spider/tree/v0.52.0/benchmarks/header_controls), wrong approvals fell from 36 to zero. Spider withheld 54 results, up from 22. If rows move, use the branch name as the key. With that key and baseline recovery at 75, Spider matched the label-based lxml rule on all 20 fields.

## Keep the old price out of the current price

Use `--repair-html` when a missing `</p>` joins a price to the next section. The [paragraph comparison](https://github.com/mstuart/blood-spider/tree/v0.52.0/benchmarks/optional_markup#separate-prices-after-an-omitted-paragraph-end) matched all 156 expected arrays with repair. Version 0.51 matched 63 with repair. The default parser matched 60 in both versions.

## Copy code without the line numbers

Run `spider prose file.html --markdown` on a [numbered file preview](https://github.com/mstuart/blood-spider/blob/v0.52.0/docs/query.md#read-a-numbered-source-listing). Spider reproduced three of four listings exactly. Syntax highlighting inside a cell can still prevent extraction.

The [388-page comparison](https://github.com/mstuart/blood-spider/tree/v0.52.0/benchmarks/reader_throughput#did-the-listing-reader-change-ordinary-pages) found no change in output. Trafilatura still scored higher on word F1.
