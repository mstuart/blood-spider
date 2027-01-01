# Blood Spider 0.43.0

## Stream articles and collections from your client

Use the [Python, Node.js and Rust clients](https://github.com/mstuart/blood-spider/blob/v0.43.0/docs/integrations.md#stream-articles-and-collections) to read articles with publisher metadata or collections with short links. Process each row as it arrives. Check the final result even if you already received a row. A later request can still fail.

With the [matching HTTPS helper](https://github.com/mstuart/blood-spider/blob/v0.43.0/docs/rolling.md#read-https-pages-as-they-arrive), you can now use `--rolling` with a window as small as the number of jobs. Spider emits replies in discovery order. All replies in a window count toward its 32 MiB limit, including rows already delivered.

On [64 large child pages](https://github.com/mstuart/blood-spider/tree/v0.43.0/benchmarks/small_rolling), a 16-page window took a median 337 ms against 706 ms for a fresh aiohttp and lxml process. A 64-page window stopped at the byte limit after 17 rows. For a mix of response sizes, start at 16.

The Python client keeps cancelled readers from consuming a later call's output. On POSIX, sending `SIGTERM` to a [pipeline worker](https://github.com/mstuart/blood-spider/blob/v0.43.0/docs/pipeline.md) stops its native crawlers before the worker exits. A blocking middleware hook can delay shutdown.

## Reuse the queue writer across leases

The local frontier keeps a SQLite connection open while it works. On [1,024 loopback HTTPS pages](https://github.com/mstuart/blood-spider/tree/v0.43.0/benchmarks/frontier_store), Spider finished sooner than 0.42 in all 16 pairs. Median paired speedups were 2.34× at four jobs and 1.77× at 16. Median peak resident memory increased by 622 KiB and 246 KiB respectively.

## Follow a moved heading across approved layouts

If you approved both a table with headings and one without, you can now [recover a moved column](https://github.com/mstuart/blood-spider/blob/v0.43.0/docs/memory.md#recover-a-moved-column) with `--recover-at 75`. Inspect the supporting snapshot before accepting a recovered value.

In the [four-column comparison](https://github.com/mstuart/blood-spider/blob/v0.43.0/benchmarks/memory_columns.md), Spider returned all 288 expected values in either approval order at 75. By default it kept 72 and withheld 216 moved values. Scrapling's adaptive lookup returned 216 incorrect values on the same permutations. An explicit heading lookup in lxml returned all 288 correctly.

## Check changing frames and Word equations

When a page replaces an [iframe](https://github.com/mstuart/blood-spider/blob/v0.43.0/docs/browser.md#authorize-assets-and-frames), Spider checks the active frame again within the original deadline. It resets the list stability check when the frame changes.

The [DOCX reader](https://github.com/mstuart/blood-spider/blob/v0.43.0/docs/documents.md#check-equations-in-word-documents) keeps Office Math quantities beside their units. Spider and Pandoc preserved all 36 values in a [synthetic table](https://github.com/mstuart/blood-spider/blob/v0.43.0/benchmarks/docx_equations.md). Spider 0.42 and python-docx each preserved 12. Check reported issues for unsupported equations.

## Check the beginnings and ends of news stories

On [625 Russian articles](https://github.com/mstuart/blood-spider/blob/v0.43.0/benchmarks/ispras/RESULTS.md#compare-later-builds), both prose modes improved word F1 on 23 pages and tied on 602. All pages returned text. Removing surrounding material also cost 30 matching tokens across nine pages. The site average favored Spider over Trafilatura, but the paired 95% interval included a tie.

Five [older articles](https://github.com/mstuart/blood-spider/blob/v0.43.0/benchmarks/daniel/LAYOUTS.md) improved on word F1. All [191 newer articles](https://github.com/mstuart/blood-spider/blob/v0.43.0/benchmarks/publishers/PROSE.md#check-for-regressions-in-043) matched 0.42. We used these pages during development. Check a fresh sample from your own archive before choosing a reader.
