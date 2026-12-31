# Five rounds of fixes for Spider 0.11

Spider 0.10.1 passed 16 of 102 checks on these fixtures. Spider 0.11.0 passed all 102. We selected the cases during development, fixed the errors they exposed and ran every case on both versions. The 102 checks mix individual metadata fields, rendered output and crawler decisions. They don't measure accuracy across the web.

## What changed in each round?

Each row counts only that round's three new groups of checks. We also reran all earlier groups, the [five existing comparisons](../competition/), [journal replay](../replay/) and the labeled catalog, talk and departure checks. Each round used the previous round's tested executable as its starting point. The development binaries all reported `0.10.1` until packaging. Use the commit IDs and binary hashes in [rounds.json](rounds.json) to distinguish them.

| Round | Article metadata | Markup and queries | Crawling | Before | After | Native tests passed |
| --- | --- | --- | --- | ---: | ---: | ---: |
| [1](https://github.com/mstuart/blood-spider/commit/06fac0d) | Scholarly citations | Spaces around inline elements | Padded links and base URLs | 2/17 | 17/17 | 192 |
| [2](https://github.com/mstuart/blood-spider/commit/e133e7d) | Split author names | XPath exclusions | Inherited Atom bases | 2/16 | 16/16 | 198 |
| [3](https://github.com/mstuart/blood-spider/commit/01ffef8) | Specialized article types | Link titles | Robots exclusions for literal symbols | 2/23 | 23/23 | 203 |
| [4](https://github.com/mstuart/blood-spider/commit/8eeb6d3) | Dublin Core | Numbered paragraphs | Bounded raw deflate | 5/22 | 22/22 | 208 |
| [5](https://github.com/mstuart/blood-spider/commit/06b3cce) | Parse.ly posts | Placeholders and inline code | RSS permalink IDs | 5/24 | 24/24 | 214 |

Each `readerN.py` compares labeled fields with Trafilatura. `markupN.py` compares rendered Markdown with markdownify through cmarkgfm, or XPath with lxml. `crawlN.py` checks Scrapy on loopback links and robots, lxml with Python URL resolution for Atom, Scrapy's internal `_inflate` helper for compression, and feedparser for RSS.

The expected answers come from the fixtures. For example, a modification date alone doesn't identify the publication date. Trafilatura's general date field can correctly describe a revision and still miss that specific label. Our decompression case expects an error when a response exceeds its limit by even one byte.

## How long did saved pages take?

These measurements use the [release candidate](release.json) on Linux x86-64 with Python 3.12.14. Each entry is a median in milliseconds. Timings include starting Spider once per batch and decoding its output. The Python libraries reused the interpreter. The inputs were already in memory. We checked every returned list against a known answer.

| Input | Spider CSS | Spider XPath | lxml CSS | Scrapling CSS |
| --- | ---: | ---: | ---: | ---: |
| 100 pages, 7 runs | 2.30 | 1.88 | 1.95 | 2.39 |
| 1,000 pages, 9 runs | 7.66 | 24.32 | 18.37 | 26.96 |

Spider resolved links on 100 pages in 3.21 ms with a common base and 2.36 ms with a different base per page. Scrapy's LinkExtractor took 24.82 ms and 7.50 ms respectively. These use different HTML fixtures. Neither test fetches a destination. On a separate 48-page, 5,267,030-byte article stream, the median fell from 19.10 ms to 12.88 ms with identical output.

The shared host had variable load. In [another run of the same release candidate](repeat.json), the 1,000-page XPath result was 9.02 ms. Use the samples to assess variation. The 100-page CSS result favored lxml in the table above. Small differences and universal rankings are unreliable here. The bulk workloads are separate from the 102 checks. Zero with no timing samples for an older CLI mode means that command was unavailable.

## Reproduce the comparisons

Build Spider with Blood 0.0.27. From the repository root, run the following commands with Python 3.12. The comparison packages are test dependencies only. The HTTP cases use loopback.

```sh
python3.12 -m venv /tmp/spider-compare
py=/tmp/spider-compare/bin/python
"$py" -m pip install -r benchmarks/iterations/requirements.txt
"$py" -I -B benchmarks/iterations/run.py --spider ./spider --require-complete > measured.json
"$py" -I -B benchmarks/competition/run.py --spider ./spider --require-complete > earlier.json
python3 -I -B benchmarks/replay/run.py --spider ./spider > replay.json
python3 -B benchmarks/check_extraction.py ./spider
```

For an older binary, omit `--require-complete`. Compare the results with [0.10.1](baseline.json) and [0.11.0](release.json). The [reader replay](reader.json) checks the extracted text and exit statuses of 1,333 saved pages. It preserves the previous output, including six non-success statuses on snippets and four on readability pages. It does not rescore the new metadata fields.
