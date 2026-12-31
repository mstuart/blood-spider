# Blood Spider 0.38.0

## Check the source of each value

If a table has two **Fare** columns, include the group and the field name in [each cell’s headers](https://github.com/mstuart/blood-spider/blob/v0.38.0/docs/adaptive.md#check-a-table-with-grouped-headers). Spider can withhold a value when a column moves to a different group.

[Read JSON-LD in a session](https://github.com/mstuart/blood-spider/blob/v0.38.0/docs/integrations.md#reuse-a-json-ld-worker) in Python, Node.js or Rust. Pick a type once, send several pages to one worker and check the number of rejected scripts on each page.

## Wait for the rows you requested

On pages that update the page number before replacing the results, use [`rowPageAttr`](https://github.com/mstuart/blood-spider/blob/v0.38.0/docs/browser.md#continue-past-a-page-of-duplicates) to check which page the rows belong to. In a browser plan, [`itemsPath`](https://github.com/mstuart/blood-spider/blob/v0.38.0/docs/browser.md#read-a-nested-array) can select a nested array before projecting API fields.

## Read saved articles and documents

Try [main Markdown](https://github.com/mstuart/blood-spider/blob/v0.38.0/docs/query.md#keep-the-main-content) on a reference table, a code example or a story in a side column. The reader also removes some groups of recommended links. Review the [development replay](https://github.com/mstuart/blood-spider/blob/v0.38.0/benchmarks/regions/REFERENCES.md) before applying these rules to an archive.

The [DOCX reader](https://github.com/mstuart/blood-spider/blob/v0.38.0/docs/documents.md) skips deleted rows and text moved elsewhere. Check the result against the document with tracked changes accepted.

## Back up crawl state before upgrading

[Single-file checkpoints](https://github.com/mstuart/blood-spider/blob/v0.38.0/docs/pages/guide.md#resume-after-interruption) now include a checksum over saved pages, crawl settings and progress. Spider reads version 1 and 3 files and writes version 5 on the next save. Older releases cannot resume that copy. Journal users can keep their existing manifests.

For large HTTPS responses, [rolling mode](https://github.com/mstuart/blood-spider/blob/v0.38.0/benchmarks/secure_frames/README.md) can read directly into the page buffer. Buffered crawls keep their previous read path.
