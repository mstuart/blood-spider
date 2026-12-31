# Blood Spider 0.25.0

## Convert the main content to Markdown

Use `spider markdown page.html --main` to skip navigation and sidebars while keeping headings, links, tables and code. The same filter works with `batch markdown --main`. Omit `--main` to keep the rest of the page. For one saved file up to 4 MiB, add `--large-file`.

The article reader now recognizes paragraphs grouped under a subheading. It also gives more weight to a run of paragraphs directly under the page body when a smaller container competes with them.

[Compare both readers with Trafilatura](https://github.com/mstuart/blood-spider/blob/v0.25.0/benchmarks/webmain/DEVELOPMENT.md) on the same 176 pages. The comparison separates the first measurements from the results after development.

## Separate entries with missing end tags

Try [`--repair-html`](https://github.com/mstuart/blood-spider/blob/v0.25.0/docs/query.md#repair-common-html-omissions-in-saved-pages) when adjacent list items merge or a repeated attribute gives you the wrong value. In [64 cases](https://github.com/mstuart/blood-spider/tree/v0.25.0/benchmarks/optional_markup), both CSS and XPath matched Cheerio on every repaired page. Existing commands keep their original behavior unless you add the flag.

## Recover unstarted work and detect worker failures

If the local HTTPS helper fails to start, another [frontier worker](https://github.com/mstuart/blood-spider/blob/v0.25.0/docs/frontier.md) can claim the batch immediately. A worker that already dispatched a request keeps its lease.

[Client sessions](https://github.com/mstuart/blood-spider/blob/v0.25.0/docs/integrations.md#reuse-a-worker-across-batches) now reject unexpected recovery in strict mode. Python closes inherited pipes after a fork. Rust reports an early worker exit even if the process returned success.
