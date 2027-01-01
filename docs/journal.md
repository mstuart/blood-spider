# Resume a large streaming crawl

Use `--stream --journal DIR` to resume a crawl whose saved HTML may exceed 32 MiB. Spider keeps one batch of new pages in memory and saves each page to disk. For a single checkpoint file with up to 32 MiB of HTML, use [`--state`](pages/guide.md#resume-after-interruption). Choose one storage mode per crawl.

If a slow response blocks new requests, try a [request window](journal-window.md). A fixed window saves the batch before emitting its first row. Rolling mode commits one visit at a time in discovery order. On restart, both modes replay the saved prefix.

## Save and replay pages

Run these commands from the repository root with a built Spider binary. Replace the example URL with a site you have permission to crawl. Choose a new directory under a trusted, writable parent. The shell redirects JSON Lines output to a separate file.

```sh
./spider crawl https://example.com/ --stream --journal collection \
  --depth 2 --limit 5 --css h1 > sample.jsonl

./spider crawl https://example.com/ --stream --journal collection --resume \
  --depth 2 --limit 100 --css h1 > collection.jsonl
```

The second command allows 100 total page attempts, including the first five if Spider used them all. It replays committed pages in discovery order, then continues with pending links. Spider checks robots rules again if work remains. A completed crawl replays without network requests.

Use a new output file on resume. Appending to the first export can duplicate rows. If you stream into a database, deduplicate by URL and row key. You can change the extraction selector because the journal stores page HTML.

Keep the seed URL, depth, renderer path, cookie path, `--follow` selector, `--paginate` setting, and `--keep-going` setting unchanged. Set `--limit` at least as high as the number of attempts already saved. To fetch fresh copies of completed pages, choose a new directory.

## Recover an interrupted run

Spider writes and syncs each new `page-N.json` before atomically replacing `manifest.json`. The number identifies the visit in the queue, so skipped visits can leave gaps. Spider emits the batch only after committing its manifest. An interruption can leave unreferenced page files or repeat requests from an unfinished batch. Resume with the same directory and leave those files in place. Cookie updates happen separately and can outlive an interrupted batch.

Before sending requests or producing output, Spider checks the queue, page URLs, response statuses, depths, and SHA-256 checksums. It reads one saved page at a time for validation and again for replay. If a segment is missing or damaged, restore a complete backup or start in a new directory. A checksum detects corruption. Anyone who can edit the directory can also replace its checksums.

### Resume a journal from an earlier version

Spider writes version 4 manifests. A checksum covers the queue, the cursor, the crawl options and each saved page's checksum. A damaged cursor could otherwise cause a pending visit to look like a skipped one. Spider stops with exit code `2` before replaying pages or fetching more data when the manifest fails validation.

Spider also reads version 2 journals. They lack a manifest checksum, so use a trusted copy and verify the pending work before you resume. [Offline export](offline.md) leaves the format unchanged. The next journal commit upgrades the manifest. Older readers reject version 4. To keep a rollback option, close the session and copy the entire directory before upgrading. Use that copy with the old reader.

## Protect the journal

- Use a local filesystem that supports advisory locks, atomic renames, and durable file and directory writes. One session holds the lock until it closes. Leave `.manifest.json.lock` in place between runs.
- Keep the directory private. It contains full pages and URLs, including query strings. On POSIX systems, use mode `0700` for the directory and `0600` for the manifest and page files. Spider rejects symbolic links for these entries. Keep cookie jars, executable helpers, schemas, and exports outside the directory.
- Plan for up to 1,000 visits, 2 MiB of HTML per page, and JSON escaping overhead. The manifest has a separate 24 MiB limit. A disk or lock failure can report `CrawlError.State`.

## Inspect missing pages

Add `--keep-going` when you want results from other pages if a child request fails. Use a fresh stats path for each run. This example writes the records to stdout and the request report to a separate JSON file.

```sh
./spider crawl https://example.com/ --depth 1 --limit 20 --stream \
  --keep-going --stats requests.json --css h1
```

If the seed succeeds and the first child returns HTTP 503 after all retries, the report for a two-page queue looks like this.

```json
{
  "attempted": 2,
  "succeeded": 1,
  "skipped": 0,
  "failed": 1,
  "pending": 0,
  "failures": [{ "index": 1, "depth": 1, "kind": "http", "status": 503 }]
}
```

The index starts at zero in discovery order. It includes the seed. Each attempted URL counts once, regardless of retries. A redirect to a page Spider already visited can count as skipped. Pending visits remain in the queue. HTTP errors have a status code. Timeouts and transport failures use `timeout` and `transport` with status zero. Reports exclude URLs and response bodies. They measure page requests independently of field validation.

With `--keep-going`, an exhausted child request or HTTP 400–599 response produces a failure record and exit `1`. A failed seed, a broken worker protocol or invalid state still ends the crawl with exit `2`. Without the option, Spider skips some child errors such as 404 and stops on an exhausted 503. Fatal errors can leave previously streamed data and an older stats file. Resume includes committed failures without retrying them.

## Pull pages from Blood

Use `open_session` to hold the journal lock. Supply the same effects and HTTP reactor as the [hooks example](../examples/hooks/src/main.blood). Set `resume: true` on the next run.

```blood
let opts = spider.CrawlOptions { journal: "collection", depth: 2, limit: 100 }
let session = spider.open_session(url, opts)?
defer spider.CrawlSession.close(move session)
while session.next_page()? is .Some(page) {
    std.sys.Stdio.eprintln(page.url)
}
```

Closing the session releases the lock even if you stop reading early. It requires `std.sys.Fs` and `std.sys.Process`. The `open_crawl`, `crawl`, and `fetch` functions reject a nonempty journal path.
