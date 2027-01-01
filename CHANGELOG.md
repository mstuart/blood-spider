# Blood Spider 0.67.0

## Keep a list with the text that explains it

`markdown --focus` now keeps short reference lists with repeated glossary entries. It can also recover unlinked lists after a description or between two paragraphs. [Run the glossary example](https://github.com/mstuart/blood-spider/blob/v0.67.0/examples/README.md#keep-links-with-their-definitions).

## Separate a product description from the rest of the store

The focus reader drops some large navigation menus, groups of customer reviews, related offers, and carousels in the site footer. If you need the reviews, use a selector or read the whole page with `markdown`. [Check a product offer](https://github.com/mstuart/blood-spider/blob/v0.67.0/docs/agents.md#check-a-product-offer) before importing a price.

## Read a newsletter with a styled headline

The article reader can match a headline with a styled first letter to the page title. One more newsletter returned a body in the 775-article replay. Five articles still came back empty.

[Compare accuracy, throughput, and memory with Trafilatura and Go Readability](https://github.com/mstuart/blood-spider/blob/v0.67.0/benchmarks/regions/READERS67.md). The results include page losses and separate the original mixed-site comparison from development work.

On [92 other WCXB sites](https://github.com/mstuart/blood-spider/tree/v0.67.0/benchmarks/wcxb/transfer), Spider scored higher on average and Trafilatura won more pages. Both runs returned text on every page.
