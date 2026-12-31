# Check one page for changes

Use `spider refresh` to monitor a page from a scheduled job. Each run prints a JSON report and saves the latest HTML with the server's HTTP validators. If the server confirms the page is unchanged, Spider can restore your HTML file without downloading the body again.

Install curl 8.4 or later, including for HTTP. Choose a page you have permission to fetch and a trusted directory for the cache and HTML. Both files can contain sensitive data. Spider replaces the file you name with `--output` on every successful run.

## Save a page and extract it offline

From the directory containing `spider`, replace the example URL with your page. Use a separate cache for each URL.

```sh
umask 077
mkdir -p monitor
./spider refresh https://example.org/news \
  --cache monitor/news.json --output monitor/news.html
```

The first successful request establishes the baseline. For example, a page containing only `<h1>Private story</h1>` produces this report.

```json
{
  "status": 200,
  "conditional": false,
  "changed": true,
  "reason": "initial",
  "markdown_changed": true,
  "bytes": 22
}
```

Run the same command again to compare against the saved version. Omit `--output` if you only need the report. Include it again on any later run to export the latest HTML, even after an HTTP 304.

Read the saved file without making another request.

```sh
./spider extract monitor/news.html --css h1
```

## Decide when to process a page

A successful refresh exits with code 0 for every row in this table. Spider sends the report to stdout even when you supply `--output`.

| `reason`       | `status` | `changed` | What happened                                                   |
| -------------- | -------- | --------- | --------------------------------------------------------------- |
| `initial`      | 200      | `true`    | Spider saved the first version.                                 |
| `content`      | 200      | `true`    | The decoded HTML differs from the last successful run.          |
| `identical`    | 200      | `false`   | The server sent the same HTML. Validators can still change.     |
| `not_modified` | 304      | `false`   | The server confirmed the saved version. Spider reused its body. |

Use `changed` for extraction jobs that depend on attributes or page structure. For a reading feed, `markdown_changed` compares the two versions using Spider's Markdown conversion. A script edit can set `changed` to `true` while leaving `markdown_changed` at `false`. The first run sets both flags to `true`. If conversion exceeds its limits during a comparison, `markdown_changed` is `null`. Fall back to `changed` in that case.

`bytes` counts the saved UTF-8 HTML bytes, including on a 304. `conditional` indicates whether the final request sent `If-None-Match`, `If-Modified-Since`, or both. Spider sends the saved ETag and Last-Modified values only to the same final URL. Without validators it fetches the page each time. A 200 replaces the previous validators, including clearing any that disappeared.

Spider requests the full page without validators when a 304 introduces an ETag for a date-only cache or upgrades a weak ETag like `W/"v1"` to `"v1"`. Two edits can share a timestamp, and a weak tag can match different HTML. Spider needs the body to associate the new tag with the right HTML. A successful follow-up sets `status` to `200` and `conditional` to `false`. If the request fails or returns another 304, Spider keeps the previous cache and HTML.

## Refresh from Blood

Call `spider.refresh(url, options)` from a Blood application with the `spider` and `http` dependencies. This function returns a `spider.RefreshResult` and can fail with `spider.CrawlError`. Use `spider.Network` and `http.Client.Reactor(spider.pool_config())` as in the [network example](../examples/hooks/src/main.blood).

Add this function to your application to extract headings only from new or changed HTML. Create the private `monitor` directory first and use one URL with this cache.

```blood
priv fn updated_headings(url: str) -> Vec<str>
    needs { std.sys.Process, std.sys.Clock, std.sys.Fs, http.Client }
    fails { spider.CrawlError, spider.ExtractError } {
    let options = spider.RefreshOptions { cache: "monitor/news.json" }
    let result = spider.refresh(url, options)?
    if !result.changed { return [] }
    let doc = spider.Document.parse(result.html)?
    doc.css("h1::text")?
}
```

Only `cache` is required. The optional `output` path defaults to an empty string. The `timeout_ms`, `delay_ms`, and `retries` settings use the same defaults and limits as the CLI.

The result contains the complete `html`, even on a 304, plus `status`, `conditional`, `changed`, and `bytes`. Match `reason` against `spider.RefreshReason` variants `.Initial`, `.Content`, `.Identical`, and `.NotModified`. The `markdown_changed` field is an `Option<bool>` with `.None` for an unavailable comparison. HTTP validators stay private.

The cache advances before `refresh` returns. If you need to retry extraction after a failure, set `output` and read the saved HTML directly.

## Run on a schedule

Use absolute paths in cron and make sure curl is on its `PATH`. This example runs hourly at 15 minutes past the hour. Replace the binary path, URL, and private directory before installing the entry.

```cron
15 * * * * /opt/spider/spider refresh https://example.org/news --cache /var/lib/spider/news.json --output /var/lib/spider/news.html
```

Spider checks robots.txt each run and checks each destination before following up to five same-origin redirects. The HTML limit is 2 MiB. Set `--timeout-ms` from 1 to 120000 per attempt (default 15000), `--delay-ms` from 0 to 60000 (default 250), and `--retries` from 0 to 5 (default 2). A longer robots delay takes precedence. The command uses the request transport for uncompressed text and does not accept cookie jars, renderers, or pool adapters.

## Recover from a failed run

Exit code 2 means the refresh failed. Keep the previous baseline after a network or policy error. Spider rejects partial responses, unexpected statuses, unsupported content, malformed or repeated validators, unsolicited 304 responses, `Cache-Control: no-store`, and `Vary: *`. Check the origin if failures persist.

For a cache error, check these conditions before retrying.

- Use the same canonical URL, including its query, and Spider user agent. After an upgrade that changes the user agent, choose a new cache file.
- Keep the cache and output distinct. Use regular files with one hard link and mode 0600 on POSIX. Spider rejects symbolic links at the final path component and reserves hidden names ending in `.lock`.
- Let an active refresh finish. Spider holds a nonblocking lock on a sibling file such as `.news.json.lock`. Leave that file in place between runs. Give different jobs separate output paths.
- If a cache is damaged, move it aside and start with a new path. The checksum detects corruption. Anyone with write access can replace the file, so keep the directory private.

Spider replaces each file atomically. It writes the HTML first, then the cache, then the report. These steps are separate. A failure after the first write can leave newer HTML beside the previous cache. A failure writing stdout can leave both files updated. Retain the HTML if you need to retry downstream processing.
