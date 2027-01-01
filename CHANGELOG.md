# Blood Spider 0.68.0

## Read pages with less repeated work

`markdown --focus` now keeps track of headings, navigation, and content as it walks a page. The command and output format stay the same. On two runs of 253 mixed pages, median paired time fell by 20.6% and 12.1% compared with 0.67. Spider matched every output and status on those pages and on 5,593 more. Individual timings varied.

[Read several pages with one worker](https://github.com/mstuart/blood-spider/blob/v0.68.0/examples/README.md#read-several-pages-with-one-worker) using Python 3.10 or later. The example keeps filenames with the Markdown and shows how to continue after an empty page.

## Compare readers on your workload

[Compare accuracy, throughput, and memory](https://github.com/mstuart/blood-spider/blob/v0.68.0/benchmarks/regions/READERS68.md). The report now includes article four-token F1 with a zero for every empty reply. Spider led Trafilatura on 775 articles combined and on the mixed groups. Trafilatura led on the 150-article group, and Go Readability used less retained memory by default on 388 mixed pages. These are results on known pages.
