# Blood Spider 0.49.0

## Read the groups in a dropdown

Use [`--repair-html` on a saved page](https://github.com/mstuart/blood-spider/blob/v0.49.0/docs/query.md#repair-common-html-omissions-in-saved-pages) to keep consecutive groups separate when a page omits closing tags. Select `select > optgroup::attr(label)` or `//select/optgroup/@label` to get the group labels. To include choices outside the groups, select `option`.

Each selector language gained [13 exact results](https://github.com/mstuart/blood-spider/tree/v0.49.0/benchmarks/optional_markup) for 24 out of 24 with repair. Cheerio matched 24 and lxml matched 16 on these six generated dropdowns. Default parsing stayed the same.

## Retrieve a story from a page with controls

When `spider prose page.html --markdown` finds no article on its first pass, it can now recognize more stories inside page-wide forms. A heading and substantial lines can identify a story even when they share one paragraph. Spider also recognizes a labelled blog post around embedded social posts. It leaves out reader replies.

On [388 known development pages](https://github.com/mstuart/blood-spider/tree/v0.49.0/benchmarks/reader_throughput), Spider recovered four stories and returned one empty result. Word F1 rose from 0.8335 to 0.8417. Trafilatura returned text for all 388 and scored 0.8623. Warm Python workers processed 311 attempts per second for Spider and 20 for Trafilatura on one logical CPU.

If the page has several forms, inspect it before retrying. For a product description, [select the relevant tab directly](https://github.com/mstuart/blood-spider/blob/v0.49.0/docs/query.md#read-the-body-of-a-story).
