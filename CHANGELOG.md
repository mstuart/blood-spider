# Blood Spider 0.8.0

- [Revisit a page](https://github.com/mstuart/blood-spider/blob/v0.8.0/docs/refresh.md) with `spider refresh URL --cache FILE`. Spider checks HTTP validators, reuses the saved body on a 304 and reports whether HTML or Markdown changed. Use a new private cache for each URL and Spider version.
- [Filter paths](https://github.com/mstuart/blood-spider/blob/v0.8.0/docs/filters.md) with `--allow-path` and `--deny-path`. Strip known tracking keys with `--drop-query` before deduplication. The crawler checks robots policy on both the original and cleaned URLs. Two next links differing only by a removed key lead to one visit.
- [Send requests from Blood](https://github.com/mstuart/blood-spider/blob/v0.8.0/docs/requests-api.md) using `Request`, `Response` and `request`. Retrieve repeated headers or parse HTML and JSON directly. Existing request files use the same transport.
- [Compare five libraries](https://github.com/mstuart/blood-spider/tree/v0.8.0/benchmarks/catalog) on a saved album catalog. The Spider 0.7 benchmark checked all 200 fields on every pass. The 0.8 reader also reproduced 0.6 text and status on 1,333 saved pages.

The CLI and library target Blood 0.0.27. Install curl 8.4 or later for refresh and explicit requests.
