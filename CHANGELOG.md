# Blood Spider 0.5.0

Read articles without a site-specific selector, find structured data inside HTML, and protect numeric fields when table columns move. The native CLI and Blood library include both new readers.

## Try the readers

From a [source checkout](https://github.com/mstuart/blood-spider/tree/v0.5.0), run these commands with the matching binary.

```sh
./spider article examples/article.html --text
./spider jsonld examples/jsonld.html --type Offer
```

- [Article text](https://github.com/mstuart/blood-spider/blob/v0.5.0/docs/articles.md) keeps the ferry announcement and skips surrounding navigation. Omit `--text` for metadata. Use `crawl URL --articles --stream` on a permitted site for one JSON record per story.
- [JSON-LD](https://github.com/mstuart/blood-spider/blob/v0.5.0/docs/jsonld.md) finds the USD 29.00 offer inside a graph and supplies its script number and JSON pointer. Review `issues` before importing a partial result.
- [Adaptive matching](https://github.com/mstuart/blood-spider/blob/v0.5.0/docs/adaptive.md) checks simple table headers and accessible labels. In 24 column orders across three keyed rows, 0.4 exported 216 wrong values. Version 0.5 withheld those 216 by default and returned all 288 correctly with `--recover-at 75`. Keep recovery off until you test your own layouts.

## Accuracy and speed

The first reader reached 0.9571 F1 on 116 held-out Scrapinghub articles. After reviewing errors, the release reader scored 0.9765 on the same pages with 44 exact matches. In a separate test of 1,018 pages across 28 languages, the initial Spider reader scored 0.9006 against Trafilatura 2.4.0’s 0.9230. This second test checks labeled snippets. We used 388 of these pages to refine the reader. On the remaining 630 pages, Spider improved from 0.9018 to 0.9144 and Trafilatura scored 0.9216. Across all 1,018 pages the release scored 0.9167 with 17 abstentions and one resource-limit error.

On 181 local files, the release reader processed 313 pages/s and Trafilatura 50 on the same Linux host. These timings exclude networking and rendering. See the [article measurements](https://github.com/mstuart/blood-spider/tree/v0.5.0/benchmarks/articles) and [multilingual results](https://github.com/mstuart/blood-spider/tree/v0.5.0/benchmarks/snippets) for inputs, scoring and reproduction steps.

## Install

Check the archive for your platform against `SHA256SUMS.txt`, extract it and run `spider --version`. Expect `spider 0.5.0`. See [Homebrew](https://github.com/mstuart/blood-spider/blob/v0.5.0/docs/homebrew.md) or [Docker](https://github.com/mstuart/blood-spider/blob/v0.5.0/docs/docker.md) for other installation options.
