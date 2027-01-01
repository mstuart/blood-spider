# Resume a crawl with a request window

Use `crawl --stream --journal DIR --window N` to keep a recoverable copy of each page while Spider fetches several URLs at the same depth. Spider saves pages and writes JSON Lines in discovery order, even when later requests finish first.

## Choose when to save progress

| Schedule                              | When Spider updates the manifest                                | What a restart can fetch again                                                                |
| ------------------------------------- | --------------------------------------------------------------- | --------------------------------------------------------------------------------------------- |
| Fixed window                          | After the whole window succeeds, before writing any of its rows | The entire unfinished window                                                                  |
| `--rolling` or `--rolling-per-worker` | After each visit in order, before writing its rows              | Any request beyond the last committed visit, including a response waiting for an earlier page |

A fixed window writes the manifest less often. Use [rolling requests](rolling.md) to save and emit early results while later requests are still running. A slow first response can hold up the rest. With either schedule, [add `--keep-going`](rolling.md#continue-after-a-child-request-fails) to record failed child requests in discovery order. A resumed crawl skips failures already recorded in the journal.

## Start a journal

Choose a site that permits concurrent requests without a delay. Run the example from the repository root with a built CLI and [HTTPS helper](https.md#choose-a-transport). Replace the URL and choose a new, private [journal directory](journal.md#protect-the-journal). Keep your output and stats files outside it.

```sh
./spider crawl https://example.com/ --https-pool ./spider-pool \
  --stream --journal catalog --jobs 4 --window 24 --rolling \
  --delay-ms 0 --retries 0 --depth 2 --limit 10 --css h1 > sample.jsonl
```

This run allows four simultaneous requests and ten total attempts, including the seed. To commit whole windows, omit `--rolling`.

Set `--jobs` between 1 and 16. The window must be at least as large as the job count. For HTTP, omit the helper and use a window up to 16. HTTP also supports `--rolling-per-worker`. For HTTPS, use the helper with a window up to 64 for both fixed and rolling requests.

Windows require zero delay and zero retries. Omit `--state`, `--cookies`, and `--auto-throttle`. A positive robots crawl delay forces serial requests.

## Resume into a new file

After the first command exits, increase the total limit and add `--resume`. Keep the [crawl settings](journal.md#save-and-replay-pages) and URL filters unchanged.

```sh
./spider crawl https://example.com/ --https-pool ./spider-pool \
  --stream --journal catalog --resume --jobs 4 --window 24 --rolling \
  --delay-ms 0 --retries 0 --depth 2 --limit 100 --css h1 \
  --stats visits.json > headings.jsonl
```

Spider replays the saved pages before fetching pending pages. Appending to the first file can duplicate rows. A failed output write can leave more pages in the journal than in the file.

Check `pending` in `visits.json` after a successful run. An attempted child that returned HTTP 404 counts toward the limit. A queued URL excluded by new robots rules costs no attempt. If the run stops before it writes stats, [export the saved pages offline](offline.md) to inspect the last committed results and queue counts.

```sh
./spider export catalog --css h1 --stats saved.json > saved.jsonl
```
