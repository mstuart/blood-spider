# Run a spider across several sites

Use `spider run PLAN.json` to crawl several starting URLs, apply an extraction schema to each page and stream verified records as JSON Lines. The runner checks the entire plan before the first network request. Use trusted plans for sites you can access. A plan can reach local services and update cookie files.

For a single chain of catalog pages, use [`crawl --paginate`](discover.md#inspect-pagination-and-crawl-pages). It can follow the next link without a job plan.

## Try it locally

Serve the included pages from the repository root.

```sh
python3 -m http.server 8765 --bind 127.0.0.1 --directory examples
```

In another terminal, run the [example job](../examples/jobs.json).

```sh
umask 077
./spider run examples/jobs.json > products.jsonl
```

Both pages list the same product. The higher priority seed runs first, so the output contains one record for `FN-01` from `original.html`. The summary goes to stderr.

```json
{
  "seeds": 2,
  "pages": 2,
  "emitted": 1,
  "rejected": 0,
  "filtered": 0,
  "duplicates": 1
}
```

## Configure a job

Use a UTF-8 JSON object up to 128 KiB. Unknown fields and duplicate object keys are errors.

| Top-level field | Meaning                                                                                                                                                  |
| --------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `seeds`         | Required array of 1–32 starting points. Each needs an absolute HTTP(S) `url`.                                                                            |
| `schema`        | Default inline extraction schema. Supply a seed's own `schema` to replace it. Every seed needs an effective schema.                                      |
| `sessions`      | Up to 32 named cookie jars. Omit to run without cookies.                                                                                                 |
| `deduplicate`   | Set to true to keep the first verified, retained row per key across the entire job. All schemas must declare the same key field name. Defaults to false. |

The runner completes one seed at a time in descending `priority` order. Priorities are nonnegative integers and default to zero. Ties preserve plan order. Within a seed, crawling is breadth-first with an independent page budget, URL history, retry policy and throttle. Redirects and discovered links stay on the seed's origin. Robots rules still apply.

| Seed setting    | Default               | Meaning                                                                                                                                           |
| --------------- | --------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------- |
| `follow`        | `a[href], area[href]` | CSS selector for links with an href.                                                                                                              |
| `depth`         | 2                     | Maximum link depth from 0 to 32. Zero fetches just the seed.                                                                                      |
| `limit`         | 50                    | Page attempts from 1 to 1000.                                                                                                                     |
| `jobs`          | 2                     | Concurrent requests per batch from 1 to 16. Cookies or a robots delay force serial requests.                                                      |
| `delay_ms`      | 250                   | Minimum pause before each content batch from 0 to 60000 ms.                                                                                       |
| `auto_throttle` | false                 | Adjust pauses to observed latency while respecting configured and robots delays.                                                                  |
| `timeout_ms`    | 15000                 | Request deadline from 1 to 120000 ms.                                                                                                             |
| `retries`       | 2                     | Retry transient failures up to 5 times. Zero disables retries.                                                                                    |
| `keep`          | All verified rows     | Use `{"field":"title","equals":"Field Notes"}` for exact, case-sensitive string comparison before typed export. An absent field fails the filter. |
| `session`       | None                  | Name of a session declared for this origin.                                                                                                       |

Each session requires a unique `name`, a canonical `origin` such as `https://shop.example` and a distinct `cookies` file path. Paths are relative to the working directory. Existing jars must be empty or use Netscape cookie format, with private permissions on Unix. Keep jars private and dedicated to one origin across runs. Reusing a session on another port or scheme in the same plan fails validation.

## Process the stream

Output starts as soon as a page yields verified rows. Each record includes `source`, `key`, `ok`, typed `data` and field-level `checks`. Pages without matching rows are skipped. Rows with failed checks count as rejected before filtering and deduplication. A missing, ambiguous or repeated key within a page stops the run. The job emits at most 100,000 rows.

Exit 0 means at least one row was emitted and none were rejected. Exit 1 means a key error, rejected rows or no output. Exit 2 signals an invalid plan or operational failure. A failure during crawling stops the job and prints partial counts before the error message. The seed count covers completed seeds only. Check the exit code before publishing the stream because earlier output remains available after a failure.
