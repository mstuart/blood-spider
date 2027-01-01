# Blood Spider 0.56.0

## Recover more of a story

Use `spider prose page.html --markdown` on [older articles, product descriptions and single posts](https://github.com/mstuart/blood-spider/blob/v0.56.0/docs/query.md#check-which-paragraphs-spider-kept). The reader can keep long inline passages between ordinary paragraphs, distinguish a description panel from a separate search form and skip an image attachment before a standalone post. For a discussion with replies, select each post directly.

On [388 known pages](https://github.com/mstuart/blood-spider/tree/v0.56.0/benchmarks/reader_throughput#which-pages-changed-in-056), Spider returned text on all 388, up from 387. Three scores improved and 385 held steady. Mean word F1 rose from 0.8504 to 0.8563. Trafilatura scored 0.8623.

## Check an installed browser CLI

Run `python3 scripts/browser.py /path/to/spider` from the repository with the renderer dependencies installed. Browser plans and their CSS validation now use the executable you pass in, even if the checkout contains a different build.
