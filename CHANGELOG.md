# Blood Spider 0.10.1

This patch includes the missing labeled train-platform results for 0.10.0 and the new results for 0.10.1. Each matched all 72 earlier decisions. Release packaging now checks field recovery and the saved answers before publishing.

## Changes since 0.9

- [Extract a list](https://github.com/mstuart/blood-spider/blob/v0.10.1/docs/pages/api.md). Add `--values` to a direct CSS or XPath selection. Existing JSON and JSON Lines commands keep their diagnostic fields.
- [Follow links in a custom attribute](https://github.com/mstuart/blood-spider/blob/v0.10.1/docs/filters.md#follow-a-custom-attribute). Use `--follow 'a.product' --follow-attr data-url`. Supply both options when resuming.
- [Read article metadata](https://github.com/mstuart/blood-spider/blob/v0.10.1/docs/articles.md) from a single JSON-LD article when HTML omits fields.
- [Import sitemap language alternatives](https://github.com/mstuart/blood-spider/blob/v0.10.1/examples/import/README.md) with `seeds FILE --from sitemap --alternates`.
- [Keep Markdown tables](https://github.com/mstuart/blood-spider/blob/v0.10.1/docs/query.md) and [convert many saved pages in one process](https://github.com/mstuart/blood-spider/blob/v0.10.1/docs/pages/api.md#process-saved-pages-in-a-batch). Each line on standard input must be a JSON string.

## Upgrading

Markdown for rectangular tables changes in this release. Refreshes on those pages can report a Markdown change even if the HTML has stayed the same. Review snapshots and downstream formatting. If you upgrade from a version before 0.9, stop older workers and back up the SQLite queue before the first open.

[Compare all five runs](https://github.com/mstuart/blood-spider/tree/v0.10.1/benchmarks/competition) and download `reader.json` with the release to check the Linux archive's output on 1,333 saved pages.
