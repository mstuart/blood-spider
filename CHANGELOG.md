# Blood Spider 0.54.0

## Keep a story’s heading and links

Run `spider prose page.html --include-title --markdown` to add a [visible story heading](https://github.com/mstuart/blood-spider/blob/v0.54.0/docs/query.md#include-the-story-heading). Without the flag, the output still starts with the body. Both modes keep links inside supported article blocks. On [48 paired examples](https://github.com/mstuart/blood-spider/tree/v0.54.0/benchmarks/block_placement#what-changes-with-the-headline-included), Spider kept all 72 body links and excluded the related panels. With the flag, the heading and body appeared in the expected order on all 48 pages.

Two of [388 known pages](https://github.com/mstuart/blood-spider/tree/v0.54.0/benchmarks/reader_throughput#how-much-did-table-wrappers-affect-the-score) scored higher with the default options. An annotation in the dataset accounts for part of that improvement. Trafilatura still led on average word F1, 0.8623 to 0.8504.

## Check measurements and formula results

Word table cells now preserve supported superscripts, subscripts and symbols. For example, `10⁻¹ m²` used to read `10-1 m2`. Excel cells inside a saved array formula range now carry the same warning as the first cell. Spider reads the saved result without recalculating the formula. [Compare the original values and controls](https://github.com/mstuart/blood-spider/tree/v0.54.0/benchmarks/office_values).
