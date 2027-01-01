# Blood Spider 0.61.0

## Use spaces in XPath function calls

You can now write `//p[last ( )]/@id` and `//p / text ( )`. Spaces in quoted values still matter. With `--repair-html`, Spider normalizes literal line endings and preserves a blank text node in a simple element with an explicit closing tag. See [which spaces Spider keeps](https://github.com/mstuart/blood-spider/blob/v0.61.0/docs/query.md#match-spaces-and-line-breaks).

Spider matched lxml on all [280 targeted checks](https://github.com/mstuart/blood-spider/tree/v0.61.0/benchmarks/xpath_spacing), up from 52. A separate three-build test on 8,192 pages favored 0.61 over 0.60 in eight of 12 pairs for each line ending. Results varied across runs. The first short batch with LF lost 12% throughput.

## Read stories inside layout tables

If a Web Forms page has no ordinary story, `prose` now checks for a dominant group of paragraphs or quotations in one cell. It recovered all six [sample stories](https://github.com/mstuart/blood-spider/tree/v0.61.0/benchmarks/postback_layouts), up from one. It left all 20 ambiguous or interactive examples empty. On 5,593 development pages, one result changed. Spider recovered 6,044 of the 6,070 reference words on that page.

## Decide when to try a second reader

The [mixed-page example](https://github.com/mstuart/blood-spider/blob/v0.61.0/examples/README.md#read-a-mix-of-stories-and-tables) runs `markdown --main` only when `prose` returns no text. It warns you before printing the broader result. Processing errors stop the script.

Across [4,611 sites](https://github.com/mstuart/blood-spider/tree/v0.61.0/benchmarks/prose_regions#retry-empty-results-in-061), the second read improved word F1 from 0.7101 to 0.7490. Using `markdown --main` on every page reached 0.7992. Trafilatura 2.4.0 reached 0.8180. These scores measure coverage of annotated regions, which can extend beyond an article.
