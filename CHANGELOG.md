# Blood Spider 0.48.0

## Keep the total out of the last price

Use [`--repair-html` on saved HTML](https://github.com/mstuart/blood-spider/blob/v0.48.0/docs/query.md#repair-common-html-omissions-in-saved-pages) when a table starts a new body or footer without closing its previous section. Both CSS and XPath now return `20` for the last price in the example. The earlier result included `Total 30`. The default parser is unchanged.

With repair enabled, each selector language returned [96 exact results out of 96](https://github.com/mstuart/blood-spider/tree/v0.48.0/benchmarks/optional_markup), up from 67. Cheerio and lxml also passed all 96. The repaired query took longer on a 1,000-row table with omitted tags in both runs. It now returns all 1,000 values where the previous version returned none.

## Recover articles with deeply nested formatting

`spider prose saved.html --markdown` can now read some articles that hit the Markdown depth limit because of repeated `span` and `font` wrappers. Links and code stay in place. Use plain text if a page still reaches the limit.

On [388 known development pages](https://github.com/mstuart/blood-spider/tree/v0.48.0/benchmarks/reader_throughput), Spider recovered three articles and returned five empty results. Word F1 rose from 0.8260 to 0.8335. Trafilatura returned text for every page and scored 0.8623. Including empty replies, Spider processed 414 attempts per second and Trafilatura processed 19 on one logical CPU. Check the result before relying on the faster reader for a new site.
