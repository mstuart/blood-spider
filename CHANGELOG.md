# Blood Spider 0.6.0

- Find products, listings and table rows with [`discover`](https://github.com/mstuart/blood-spider/blob/v0.6.0/docs/discover.md). Trace individual fields to their source. Add `--paginate` to a crawl to follow a single next link.
- [Save multiple reviewed layouts](https://github.com/mstuart/blood-spider/blob/v0.6.0/docs/memory.md) with `learn`. Check the latest layout and use earlier ones to propose replacements for the same row key. Automatic recovery stays off by default.
- [Collect growing lists](https://github.com/mstuart/blood-spider/blob/v0.6.0/docs/browser.md) in Chromium with a bounded click or scroll loop. Wait for stable counts and capture open shadow roots. Browser support requires the separate Node package.
- Extract story sections split across multiple article elements and keep the opening post of a discussion. On [134 new pages](https://github.com/mstuart/blood-spider/tree/v0.6.0/benchmarks/readability), Spider scored 0.9393 F1 and Trafilatura scored 0.9329. The paired interval includes zero. Spider missed more text and returned fewer unrelated passages.

Download the archive for your platform and verify it against `SHA256SUMS.txt`. Run `spider --version` to check the installation. Source builds use Blood 0.0.27.
