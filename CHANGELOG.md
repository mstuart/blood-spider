# Blood Spider 0.19.0

## Omit controls from lists

Add `--filter-controls` to `collection`, `batch collection`, `crawl --collections` or `export --collections` to skip likely menus, filters and action links. The option affects returned text. Crawls still follow links in the original document. [Try the examples](https://github.com/mstuart/blood-spider/blob/v0.19.0/docs/collections.md) or use the Blood, Python, JavaScript, TypeScript and Rust clients.

On [90 previously measured pages](https://github.com/mstuart/blood-spider/tree/v0.19.0/benchmarks/controls), filtering improved mean word F1 from 0.7438 to 0.7683. Seven pages lost accuracy. Check your own pages before turning it on.

## Read larger saved pages

Add `--large-file` to `article FILE` or `collection FILE` to read trusted local UTF-8 HTML up to 4 MiB. Network, batch and renderer limits stay unchanged. This recovered the one page that exceeded the default 2 MiB limit.

## Transfer large HTTPS responses on Linux

On a trusted Linux host, set `SPIDER_POOL_MEMFD=1` to try [memory-backed transfers](https://github.com/mstuart/blood-spider/blob/v0.19.0/docs/https.md) with `--https-pool` and `--window`. The setting defaults off. Any process with access to worker descriptors can read and retain response data. Leave it off for sensitive data or on a shared host.

On [129 large pages over loopback HTTPS](https://github.com/mstuart/blood-spider/tree/v0.19.0/benchmarks/poolstore), median elapsed time fell from 650 ms to 373 ms. A custom aiohttp and lxml crawler took 1,123 ms. These timings include startup and output. Network latency and response sizes can change the result.
