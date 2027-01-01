# Blood Spider release history

Find [release notes and downloads](https://github.com/mstuart/blood-spider/releases) for each tag. The comparisons below describe the versions measured at the time. See [benchmarks](benchmarks/README.md) for current workloads, scripts, and raw results.

## Recent changes

| Version | What you can do |
| --- | --- |
| [0.70](https://github.com/mstuart/blood-spider/releases/tag/v0.70.0) | [Check a linked list against the story](examples/README.md#check-a-list-against-the-story), [compare extraction results](benchmarks/regions/READERS70.md) and [measure a batch worker](benchmarks/reader_throughput/FRAMES70.md). |
| [0.69](https://github.com/mstuart/blood-spider/releases/tag/v0.69.0) | [Retry an empty article](docs/articles.md#recover-a-story-split-across-saved-html), [check the original and recovered answers](docs/agents.md#check-a-saved-article-before-answering), and [compare both modes](benchmarks/regions/READERS69.md). |
| [0.68](https://github.com/mstuart/blood-spider/releases/tag/v0.68.0) | [Read several pages in one process](examples/README.md#read-several-pages-with-one-worker), [handle empty results](docs/agents.md#keep-a-source-for-each-batch-result), and [compare focused Markdown across versions](benchmarks/regions/READERS68.md). |
| [0.67](https://github.com/mstuart/blood-spider/releases/tag/v0.67.0) | [Keep links with their definitions](examples/README.md#keep-links-with-their-definitions), [verify a glossary link](docs/agents.md#verify-a-glossary-link), and [compare the two mixed-site runs](benchmarks/regions/READERS67.md). |
| [0.66](https://github.com/mstuart/blood-spider/releases/tag/v0.66.0) | [Check repeated instructions](examples/README.md#check-repeated-desktop-and-mobile-instructions), [handle conflicting times](docs/agents.md#resolve-conflicting-instructions), and [compare 775 known articles and two mixed-page samples](benchmarks/regions/READERS66.md). |
| [0.65](https://github.com/mstuart/blood-spider/releases/tag/v0.65.0) | [Read a guide or service notice](examples/README.md#read-a-guide-and-a-service-notice), [verify a detour](docs/agents.md#verify-a-fact-in-a-guide), and [compare three groups of articles with mixed pages](benchmarks/regions/READERS65.md). |
| [0.64](https://github.com/mstuart/blood-spider/releases/tag/v0.64.0) | [Read mixed pages from three clients](docs/integrations.md#read-a-mixed-layout), [choose an MCP mode](docs/pages/guide.md#connect-an-mcp-client), and [compare labeled articles and mixed layouts](benchmarks/regions/READERS64.md). |
| [0.63](https://github.com/mstuart/blood-spider/releases/tag/v0.63.0) | [Extract a corrected timetable](examples/README.md#read-a-timetable-with-a-correction), [keep a cited discussion](docs/articles.md#read-a-research-paper) and [check measured gains and losses](benchmarks/regions/PROSE.md). |
| [0.62](https://github.com/mstuart/blood-spider/releases/tag/v0.62.0) | [Choose a reader for mixed pages](examples/README.md#compare-readers-on-the-same-page), [compare accuracy and performance](benchmarks/regions/READERS.md) and [check values before an agent imports them](docs/agents.md). |
| [0.61](https://github.com/mstuart/blood-spider/releases/tag/v0.61.0) | [Match XPath whitespace](benchmarks/xpath_spacing/), [read a story inside a layout table](benchmarks/postback_layouts/) and [retry an empty result](examples/README.md#read-a-mix-of-stories-and-tables). |
| [0.60](https://github.com/mstuart/blood-spider/releases/tag/v0.60.0) | [Transfer large HTTPS pages](docs/https.md#try-rolling-transfers), [check earlier labels](docs/memory.md#when-every-selector-has-disappeared) and [repair column groups](benchmarks/optional_markup/#separate-column-groups). |
| [0.59](https://github.com/mstuart/blood-spider/releases/tag/v0.59.0) | [Check a label after it disappears](docs/memory.md#a-label-disappears-and-comes-back), [measure repeated queries](benchmarks/optional_markup/#how-does-a-title-affect-a-repaired-query) and [compare older news stories](benchmarks/legacy_news/). |
| [0.58](https://github.com/mstuart/blood-spider/releases/tag/v0.58.0) | [Detect a currency switch inside a wrapper](benchmarks/offer_wrappers/), [recover a dropped lease renewal](docs/pipeline.md#connect-another-host) and [compare article and main text readers](benchmarks/prose_regions/) |
| [0.57](https://github.com/mstuart/blood-spider/releases/tag/v0.57.0) | [Ignore sample links and separate nested prices](benchmarks/optional_markup/#ignore-sample-links-and-separate-nested-prices), [check crossed-out amounts](docs/memory.md) and [handle middleware failures](docs/pipeline.md) |
| [0.56](https://github.com/mstuart/blood-spider/releases/tag/v0.56.0) | [Recover a product description, an older article or a single forum post](benchmarks/reader_throughput/#which-pages-changed-in-056) and [choose a selector for other layouts](docs/query.md#check-which-paragraphs-spider-kept) |
| [0.55](https://github.com/mstuart/blood-spider/releases/tag/v0.55.0) | [Keep footer totals out of prices](benchmarks/optional_markup/#separate-direct-rows-from-a-footer), [check retry timing](benchmarks/rolling_failures/) and [wait for stable rows](docs/browser.md#collect-a-changing-list) |
| [0.54](https://github.com/mstuart/blood-spider/releases/tag/v0.54.0) | [Keep the story heading and links](benchmarks/block_placement/#what-changes-with-the-headline-included), [read formatted measurements](benchmarks/office_values/#word-table-values) and [check Excel formula results](docs/documents.md#check-cached-formula-results-in-excel) |
| [0.53](https://github.com/mstuart/blood-spider/releases/tag/v0.53.0) | [Copy highlighted source](benchmarks/numbered_code/#what-changes-with-highlighting), [recover long articles](benchmarks/reader_throughput/#which-pages-improved-in-053) and [set a request deadline in each client](docs/integrations.md#set-a-request-deadline). |
| [0.52](https://github.com/mstuart/blood-spider/releases/tag/v0.52.0) | [Detect swapped table values](benchmarks/header_controls/), [keep old prices out of new prices](benchmarks/optional_markup/#separate-prices-after-an-omitted-paragraph-end) and [copy a numbered listing](benchmarks/numbered_code/). |
| [0.51](https://github.com/mstuart/blood-spider/releases/tag/v0.51.0) | [Keep successful rows when a child request fails](docs/rolling.md#continue-after-a-child-request-fails) and [plan for the first retry on an older queue](docs/frontier.md#plan-for-the-first-retry-on-an-older-queue). |
| [0.50](https://github.com/mstuart/blood-spider/releases/tag/v0.50.0) | [Keep row labels and values together in an article](docs/query.md#keep-a-table-in-a-story) and [check table accuracy against Trafilatura](benchmarks/prose_tables/). |
| [0.49](https://github.com/mstuart/blood-spider/releases/tag/v0.49.0) | [Separate dropdown groups](benchmarks/optional_markup/#read-a-dropdown-with-several-groups) and [recover articles beside form controls and embedded posts](benchmarks/reader_throughput/#which-forms-and-blog-posts-did-the-reader-recover). |
| [0.48](https://github.com/mstuart/blood-spider/releases/tag/v0.48.0) | [Keep footer totals out of prices](docs/query.md#repair-common-html-omissions-in-saved-pages) and [recover deeply styled articles](benchmarks/reader_throughput/#did-deeper-pages-need-a-different-fix). |
| [0.47](https://github.com/mstuart/blood-spider/releases/tag/v0.47.0) | [Read a story inside a page-wide form](docs/query.md#read-the-body-of-a-story) and [compare both readers on 388 mixed pages](benchmarks/reader_throughput/#how-often-did-the-form-fallback-help). |
| [0.46](https://github.com/mstuart/blood-spider/releases/tag/v0.46.0) | [Keep linked lists in rendered articles](benchmarks/technical/), [read deeply styled paragraphs](docs/query.md#read-the-body-of-a-story) and [stop repeated redirects](docs/pages/api.md#network-and-crawl-options). |
| [0.45](https://github.com/mstuart/blood-spider/releases/tag/v0.45.0) | [Stop helpers on a batch timeout](docs/integrations.md) and [skip links padded with nonbreaking spaces](benchmarks/daniel/LAYOUTS.md#which-pages-changed-in-045). |
| [0.44](https://github.com/mstuart/blood-spider/releases/tag/v0.44.0) | [Stop a pending Node.js crawl](docs/integrations.md#finish-or-cancel-a-crawl), [wait through iframe reloads](docs/browser.md#authorize-assets-and-frames) and [diagnose large HTTPS windows](docs/rolling.md#read-https-pages-as-they-arrive). |
| [0.43](https://github.com/mstuart/blood-spider/releases/tag/v0.43.0) | [Stream articles from Python, Node.js or Rust](docs/integrations.md#stream-articles-and-collections), [follow a moved column](docs/memory.md#recover-a-moved-column) and [wait on the active iframe](docs/browser.md#authorize-assets-and-frames). |
| [0.42](https://github.com/mstuart/blood-spider/releases/tag/v0.42.0) | [Resume a crawl with a request window](docs/journal-window.md), [find an enclosing element](docs/query.md#find-the-nearest-enclosing-element) and [wait for several API responses](docs/browser.md#wait-for-several-responses-from-one-interaction). |
| [0.41](https://github.com/mstuart/blood-spider/releases/tag/v0.41.0) | [Check saved table headings](docs/memory.md#how-spider-resolves-disagreements), [schedule requests from your client](docs/integrations.md#schedule-concurrent-requests), [match a path inside `:has()`](docs/query.md#select-a-parent-with-a-specific-child-path) and [replace an export file safely](docs/pipeline.md#replace-an-export-file-safely). |
| [0.40](https://github.com/mstuart/blood-spider/releases/tag/v0.40.0) | [Check the currency, unit and variant](docs/adaptive.md#check-a-price-when-the-sku-stays-the-same), [wait for every row](docs/browser.md#wait-for-all-rows-on-each-page) and [pick one match across several lists](docs/query.md#select-one-match-across-several-parents). |
| [0.39](https://github.com/mstuart/blood-spider/releases/tag/v0.39.0) | [Crawl listings and details](docs/detail.md), [check product identity](docs/adaptive.md#catch-a-price-from-a-different-product) and [read story bodies](docs/query.md#read-the-body-of-a-story). |
| [0.38](https://github.com/mstuart/blood-spider/releases/tag/v0.38.0) | [Check grouped table headers](docs/adaptive.md#check-a-table-with-grouped-headers), [read nested API rows](docs/browser.md#read-a-nested-array) and [reuse a JSON-LD worker](docs/integrations.md#reuse-a-json-ld-worker). |
| [0.37](https://github.com/mstuart/blood-spider/releases/tag/v0.37.0) | [Keep a Markdown worker open](docs/integrations.md#reuse-a-markdown-worker), [advance through duplicate pages](docs/browser.md#continue-past-a-page-of-duplicates) and [check price evidence](docs/discover.md#check-a-price-before-you-import-it). |
| [0.36](https://github.com/mstuart/blood-spider/releases/tag/v0.36.0) | [Detect a recycled table key](docs/adaptive.md#detect-a-recycled-row-key), [read scanned PDF pages](docs/documents.md#read-scanned-pdf-pages) and [process JSON-LD in batches](docs/jsonld.md#read-several-saved-pages). |
| [0.35](https://github.com/mstuart/blood-spider/releases/tag/v0.35.0) | [Check ARIA column headings](docs/adaptive.md#detect-a-recycled-aria-grid-cell), [match indeterminate controls](docs/query.md#match-indeterminate-controls-in-saved-html) and [check the journal before resuming](docs/journal.md#resume-a-journal-from-an-earlier-version). |
| [0.34](https://github.com/mstuart/blood-spider/releases/tag/v0.34.0) | [Resolve links across different sites in one batch](docs/integrations.md#resolve-links-from-different-page-urls), [wait for a specific API request](docs/browser.md#distinguish-requests-to-the-same-path) and [preserve exact prices](docs/pipeline.md#preserve-exact-prices). |
| [0.33](https://github.com/mstuart/blood-spider/releases/tag/v0.33.0) | [Check a label against its browser row](docs/browser.md#match-a-label-to-its-row) and [identify merged spreadsheet headings](docs/documents.md). |
| [0.32](https://github.com/mstuart/blood-spider/releases/tag/v0.32.0) | [Catch a control that moved to another form](docs/adaptive.md#check-which-form-owns-a-control) and [read older news layouts](docs/articles.md). |
| [0.31](https://github.com/mstuart/blood-spider/releases/tag/v0.31.0) | [Resolve feed links](benchmarks/feed_bases/) and [include presentation notes](docs/documents.md). |

<details>
<summary>Earlier changes from 0.14 through 0.30</summary>

## What changed in 0.30

- [Check the group around an input](docs/adaptive.md#check-a-named-aria-group) before using the value. An unchanged label can belong to the wrong address.
- [Resume partially leased work](docs/frontier.md) and honor a server's retry deadline even when it exceeds the remaining lease.
- Skip link-heavy sidebars after the story with [`markdown --main`](docs/query.md#keep-the-main-content). See [the comparison on 388 known pages](benchmarks/webmain/COLUMNS.md).
- [Build a Linux container](docs/docker.md) on ARM64 or x86-64.

## What changed in 0.29

- Keep code language labels and link destinations when converting [HTML to Markdown](docs/query.md#convert-a-page-to-markdown). Compare [12 documentation examples](benchmarks/markdown/) and [388 known web pages](benchmarks/webmain/STRUCTURE.md).
- [Require one nonblank price per row](docs/browser.md#require-a-single-price-per-row) in a browser plan or live session. A duplicate price blocks collection until the page settles or the round times out.
- Read [Word footnotes and endnotes](docs/documents.md) with the location of the first referring paragraph.
- [Bound batch execution time](docs/integrations.md) in the Python, Node.js and Rust clients, even if a wrapper leaves its pipes open.
- [Stop a pipeline worker](docs/pipeline.md) if a stalled renewal puts its lease at risk.

## What changed in 0.28

- [Stream HTTPS results](docs/rolling.md#read-https-pages-as-they-arrive) as each page becomes available in a large request window. Check the exit status before publishing partial rows.
- [Check a form field and its group](docs/adaptive.md#check-a-form-field-against-its-label) to catch a switch from shipping to billing when both inputs use the same postal code label.
- [Select a link by its full text](docs/query.md) with `//a[normalize-space(.)='Buy now']/@href`. The label can span multiple elements.
- [Retry an interrupted queue handoff](docs/frontier.md) without waiting for lease expiry when Spider can prove the receiver never got a complete claim.
- Recover deeply formatted stories and long chapter directories with [`markdown --main`](docs/query.md#keep-the-main-content).

## What changed in 0.27

- Keep four connections busy when one page is slow. Try [rolling requests for HTTP](docs/rolling.md) or [a larger request window for HTTPS](docs/https.md#refill-a-larger-https-window). The worker still checks for backoff instructions before starting more requests.
- [Read the main content or repair HTML](docs/integrations.md#keep-just-the-main-content-or-repair-saved-html) in Python, JavaScript or Rust. You can pass a single saved page or a batch of pages.
- Use [`spider_read`](docs/pages/guide.md#connect-an-mcp-client) to turn HTML into Markdown or read an article or directory through MCP. The tool only processes the HTML in the call.
- [Wait for content inside a frame](docs/browser.md#authorize-assets-and-frames) even if the page replaces the entire iframe while loading.
- [Read XLSX workbooks](docs/documents.md) that contain blank cells saved by openpyxl, without losing the other values in the worksheet.

[Compare throughput and memory](benchmarks/refill_memory/RESULTS.md) on small and large responses. [Check extraction accuracy on 212 pages from 147 sites](benchmarks/webmain/PROSPECTIVE_RESULTS.md).

## What changed in 0.26

- Check for a [change of fare or billing group](docs/adaptive.md#check-a-form-field-against-its-label) when an input sits inside its label or a fieldset. Existing snapshots work.
- Use [`shadow: true`](docs/browser.md#collect-rows-by-key) on a collection field to read a price or identifier inside an open web component.
- Check [CSS `:empty`](docs/query.md#match-empty-elements) selectors that used to match elements containing spaces. For exact class separators in a saved page, use [`--repair-html`](docs/query.md#preserve-class-separators-in-saved-html).
- Read [deeply nested documents and article bibliographies](benchmarks/webmain/REFINEMENT.md) with `markdown --main`. One input over 2 MiB needs `--large-file` too.
- Recover [expired work](docs/frontier.md) while another site is waiting for its crawl delay. Compare the [effects of uneven response times](benchmarks/window_tail/) on HTTP and HTTPS requests.

## What changed in 0.25

- Run [`markdown --main`](docs/query.md#keep-the-main-content) to keep headings, links, tables and code while removing common navigation. Use `--large-file` for one saved file up to 4 MiB.
- Try [`--repair-html`](docs/query.md#repair-common-html-omissions-in-saved-pages) if a saved list merges two entries or a repeated attribute gives you a different value from the browser.
- [Queue workers](docs/frontier.md) now return unstarted work when the local HTTPS helper fails to launch. Other workers can claim those visits immediately.
- [Client sessions](docs/integrations.md#reuse-a-worker-across-batches) reject unexpected recovery in strict mode. Python releases inherited pipes after a fork and Rust reports early worker exit.

See [the first comparison with Trafilatura on 176 mixed pages](benchmarks/webmain/RESULTS.md) and [the follow-up measurements](benchmarks/webmain/DEVELOPMENT.md).

## What changed in 0.24

- [Preserve URL parameters](docs/query.md#preserve-query-parameters) such as `&region=US` in links and attribute queries. Generated CSS paths also distinguish top-level elements from nested copies.
- [Check a form field against its label](docs/adaptive.md#check-a-form-field-against-its-label). If `Adult fare` becomes `Child fare`, a saved layout can now withhold the value even when the input ID stays the same.
- [Collect a changing list](docs/browser.md#collect-a-changing-list) in smaller steps with `scrollBy`, including inside a `scrollContainer`.
- [Read chart data and table positions](docs/documents.md) from Office files and check PDF pages for form fields.
- [Compare HTTPS window sizes](benchmarks/poolstore/). The opt-in Linux memory store now works when the window has as many requests as available jobs.

## What changed in 0.23

When one site times out on `robots.txt`, [the local queue worker](docs/frontier.md) records the failed visits and continues with other sites. Retry them with `frontier requeue`. An expired lease still leaves work pending.

The article reader recognizes more [sectioned stories and older layouts](docs/articles.md#check-for-missing-sections). [Compare the revised outputs](benchmarks/prospective/DEVELOPMENT.md) with the first score on the same pages.

## What changed in 0.22

On [295 previously unscored articles](benchmarks/prospective/RESULTS.md), Spider matched 57 exactly and returned six empty results. Trafilatura matched 39 exactly and had higher mean word F1. Both Spider versions returned the same text on every page.

The article reader can recover a story inside a sharing panel and handle a malformed browser conditional that hides the start of a page. [Check all 492 previously scored articles](benchmarks/unseen/body.md), including the 23 that used to return no text.

For repeated extraction, Spider now indexes a saved baseline when the batch starts. This helps when each new page contains only a few of the saved keys. [Compare four workloads](benchmarks/indexing/) before deciding how to split a batch.

## What changed in 0.21

Reuse one extraction worker across batches in Python, Node.js or Rust. [Open a session](docs/integrations.md#reuse-a-worker-across-batches) when pages arrive over time and use the same schema or saved layout. [Compare the timings](benchmarks/sessions/) with starting a fresh worker for each batch.

## What changed in 0.20

[Compare the latest saved-page measurements](benchmarks/titles/). Ten readers extracted 10,000 titles each. A separate test checks prices after a layout change.

- [Check text for drift](docs/memory.md#check-the-text-inside-a-matched-element) when an unchanged wrapper contains deleted or hidden values.
- [Use a predicate after a position](docs/query.md) to test the first or last sibling. Predicate order matters.
- [Check API identifiers](docs/browser.md#wait-for-an-api-response) before relying on numeric browser waits. Spider rejects integers that JavaScript cannot represent safely.
- [Release an abandoned claim](docs/frontier.md#release-an-abandoned-claim) once you know the worker stopped. A late reply cannot overwrite the replacement worker's result.

## What changed in 0.19

**Reduce noise on directories.** Compare `spider collection examples/catalog-controls.html --text` with the same command plus `--filter-controls`. On [90 previously measured pages](benchmarks/controls/), filtering improved word F1 on 55 pages and reduced it on seven. Compare your results before turning it on for a full crawl.

**Read a larger saved file.** Add `--large-file` to `article FILE` or `collection FILE` to read trusted local HTML up to 4 MiB. In [reader batches](docs/pages/api.md#process-saved-pages-in-a-batch), that flag also raises the HTML limit. The encoded JSON string must still fit in 4 MiB. Network limits stay unchanged.

**Transfer large HTTPS responses on Linux.** An optional [memory-backed transfer](docs/https.md#transfer-large-responses-on-linux) can reduce copying. Read the access and memory warnings before enabling it.

## What changed in 0.17

If your site serves several versions of the same page, [approve the layouts](docs/memory.md) and check an archive in one process with `batch extract --memory`. Each frame starts with the same approvals. Reading a page never adds a new layout. The [Python, JavaScript and Rust clients](docs/integrations.md#use-several-approved-layouts) expose the same rule.

The [comparison on 330 previously unscored articles](benchmarks/reserved/) found that Spider 0.16 missed ten. Its mean word F1 was 0.9225. Trafilatura returned text for every page and scored 0.9413. We now use those 330 pages for regression tests. A [second check for populated layout placeholders](benchmarks/slots/) recovered two articles and brought Spider’s mean word F1 to 0.9284.

## What changed in 0.16

**Check an archive with one process.** Use [`batch extract`](docs/pages/api.md#check-multiple-fields-on-each-page) to read typed rows, compare every page to a saved baseline and keep field statuses. The [Python, Node.js and Rust clients](docs/integrations.md#check-typed-rows-against-a-saved-page) support the same checks.

```sh
python3 -c 'import json, pathlib
for name in ("original", "changed"):
    print(json.dumps(pathlib.Path(f"examples/{name}.html").read_text(encoding="utf-8")))' |
  ./spider batch extract --schema examples/product.json
```

The first reply includes a price of 29. In the second, the selector and the witness disagree. The price is `null` and its status is `conflict`. Expect exit code 1. To check whether a value still belongs to its original label, use a [saved baseline](docs/adaptive.md). In [seven timed rounds on 32 saved pages](benchmarks/checked/), baseline recovery took a median of 5.98 ms in two batches and 56.96 ms in separate CLI calls. A custom lxml reader running inside Python took 3.03 ms. Both returned the same 222 valid prices.

**Keep a local copy of crawl results.** A later task can finish first. [`frontier changes`](docs/frontier.md#sync-results-while-workers-continue) gives you a cursor that follows completed writes. Save it in the same transaction as the rows you apply. The [late completion comparison](benchmarks/changes/) checks the copy against a complete export.

**Keep less HTML in memory.** Streaming crawls can release consumed pages when no checkpoint needs them. On [large local pages](benchmarks/sustained/), the 0.16 build reduced peak memory in all 72 paired comparisons. On a 129-page crawl, HTTP finished faster and HTTPS took longer in both runs.

**Read past repeated previews.** The reader can now skip groups of preview cards embedded in prose. [One previously scored article changed](benchmarks/cards/). It contained 1,282 fewer extra words and lost 27 matching words. The reader still included unrelated text.

## What changed in 0.15

- **Check which price you collected.** Spider compares [grouped headers and linked labels](docs/adaptive.md#check-a-table-with-grouped-headers) with the saved page. On [294 generated field checks](benchmarks/associations/), `--recover-at 75` returned all 222 valid prices and withheld all 72 ambiguous or missing ones. Version 0.14 published 210 incorrect prices. Test recovery against your own layouts before enabling it.
- **Wait for the right response.** Add [`waitApi` to a browser plan](docs/browser.md) to wait for a declared field after an action. The [stock plan](examples/browser-api.json) waits for availability.
- **Retry transient crawl failures.** Use [`frontier requeue`](docs/frontier.md) to return eligible failures to the queue without restarting completed work.
- **Read deeper documents.** The article reader handles up to 1,024 open elements. On the [150-page replay](benchmarks/depth/), one page changed. It now returns relevant text mixed with unrelated passages. Mean word F1 improved and four-word sequence F1 declined.

## What changed in 0.14

- Use [native XPath unions](docs/query.md) to combine selectors. For example, `./spider extract examples/original.html --xpath '//h1 | //h2' --values` returns each matching element once in document order. To combine different projections such as `//a/@href | //img/@src`, use the [XPath 1.0 command](docs/xpath.md).
- The reader checks a skipped layout again when it finds no article text. The new pass recovered 10 of 33 previously missed articles in the [Dragnet regression check](benchmarks/unseen/diagnostics.md#replay-the-014-changes). On [150 new WCXB articles](benchmarks/wcxb/), Spider matched 0.13 at 0.9505 mean word F1. Trafilatura scored 0.9681.
- The crawler uses less memory for [large response bodies](benchmarks/bodies/). The [bulk import benchmark](benchmarks/ingest/) measures time to add URLs to the disk queue, including workloads with many origins.

</details>

## When to use a request window

Try `--window 16` when fetching many pages from one level. For large HTTP responses, [give each worker a connection](docs/rolling.md#give-each-worker-a-connection) with `--rolling-per-worker`. For a site with occasional slow responses, [compare fixed windows and rolling HTTP](docs/rolling.md) at the same concurrency. In [504 local crawls](benchmarks/sustained/COMPARE.md) we tested an earlier refill and rejected it. It won only 35 of 72 pairs against the existing schedule.

If a slow response regularly stalls a batch, try [a request window](docs/https.md#keep-requests-moving-when-some-pages-are-slow) on a site that permits concurrent requests with no delay. Keep four requests in flight and queue up to 16 URLs at the same depth.

```sh
./spider crawl https://example.org/ --https-pool ./spider-pool \
  --jobs 4 --window 16 --delay-ms 0 --retries 0 --depth 1 --limit 17 --stream
```

On a [65-page local crawl](benchmarks/windows/) with mixed response times, the median for Spider 0.13 fell from 250 to 155 ms over HTTP and from 287 to 178 ms over HTTPS. Each comparison used six paired rounds at the same concurrency. Uniform HTTP responses took 124 ms with fixed batches and 128 ms with a window. Keep fixed batches for cookies, retries, automatic throttling or checkpoints.

For large persistent crawls, compare [queue costs at one million URLs](benchmarks/scale/). A local worker can now visit another origin while one waits. Use [`--robots-ttl-ms`](docs/frontier.md#control-the-workload) to reuse a policy briefly within a worker.

## Performance on 0.12

The [0.12 benchmarks](benchmarks/field/) measure one million queued URLs, title extraction on 10,000 Rust documentation pages, verified HTTP and HTTPS crawls, Chromium startup, crash recovery and multilingual article quality. Each task checks the output before reporting a time. The [raw results](benchmarks/field/results/) include unsuccessful extractions and memory samples.

| Task | Spider 0.12 | Comparison |
| --- | ---: | --- |
| [Read 10,000 titles](benchmarks/field/#extract-10000-titles) | 0.568 s | Spider 0.11 took 0.566 s and Selectolax took 2.419 s. All readers matched every title. |
| [Read 1,018 articles](benchmarks/field/multilingual.md) | 0.9331 F1 | Trafilatura scored 0.9230. Spider kept fewer unwanted passages and missed seven more wanted passages. |
| [Crawl 1,000 local pages](benchmarks/field/peer.md) | 1,306 HTTP and 746 HTTPS pages/s | The asynchronous Python client reached 993 HTTP and 944 HTTPS pages/s. |
| [Import 1.1 million seeds](benchmarks/field/#load-the-queue) | 19.63 s | The queue retained 1 million distinct URLs with a peak of 23.7 MiB. No pages were downloaded. |

These are local measurements on a shared Linux host. The table shows three-run medians for speed comparisons. A [nine-round repeat](benchmarks/field/results/repeat-peer.json) reversed the HTTP and HTTPS rankings. Spider reached 997 HTTP and 1,132 HTTPS pages/s. Most title pages have similar markup. Both article readers have used the passage labels during development. Check your own sites before choosing a reader or sizing workers.

## Catalog extraction speed

On [40 saved album reviews](benchmarks/catalog/), five libraries returned the same 200 values on every pass. Median times include five queries for artist, album, score, review URL and cover URL.

| Library | Parse and query | Reuse a parsed tree |
| --- | ---: | ---: |
| Blood Spider 0.9.0 | 0.1485 ms | 0.0508 ms |
| goquery 1.14.0 | 0.9268 ms | 0.1851 ms |
| lxml 6.2.1 | 1.2232 ms | 0.5774 ms |
| Scrapling 0.5.4 | 1.6244 ms | 0.8149 ms |
| Cheerio 1.2.0 | 4.5739 ms | 0.9059 ms |

These are warm runs on one saved page on a shared Linux host. The benchmark excludes startup and network time. See [all samples and p95](benchmarks/catalog/spider-0.9.0.json).

## Extraction accuracy

### First comparisons on unfamiliar sites

| Sample | Reader and metric | Spider | Trafilatura 2.4 |
| --- | --- | ---: | ---: |
| [625 Russian news pages on 105 sites](benchmarks/ispras/RESULTS.md) | 0.39 prose text, word F1 averaged by site | 0.8328 | 0.8652 |
| [191 news articles on 97 sites](benchmarks/publishers/RESULTS.md) | 0.37 main Markdown against edited article text, word F1 averaged by site | 0.8011 | 0.9233 |
| [5,593 mixed pages on 4,611 sites](benchmarks/regions/RESULTS.md) | 0.33 main Markdown against annotated HTML, word F1 averaged by site | 0.7947 | 0.8180 |
| [1,171 news pages on 385 sites](benchmarks/daniel/RESULTS.md) | 0.28 article text, word F1 averaged by site | 0.8785 | 0.8535 |
| [212 mixed pages on 147 sites](benchmarks/webmain/PROSPECTIVE_RESULTS.md) | 0.26 main Markdown, word F1 averaged by page | 0.8260 | 0.8699 |

The samples represent different tasks. On Russian news, the paired 95% interval for Spider minus Trafilatura was −0.0740 to +0.0043. On the 4,611-site comparison it was −0.0296 to −0.0173. Spider had three errors and three empty results on those mixed pages. On the 97-site comparison, Spider matched more reference words and returned substantially more extra text. The 385-site sample dates from 2011–2012.

In a separate [pilot on technical writing](benchmarks/technical/), all three readers returned text for all 13 articles. With equal weight per site, word F1 was 0.9824 for Spider 0.43, 0.9846 for Trafilatura and 0.9968 for Mozilla Readability. Eleven pages came from one publisher. The pilot includes linked lists and code samples but covers only three sites.

### After reviewing the articles

After we reviewed the [13 technical articles](benchmarks/technical/), Spider 0.46 recovered 483 missing words on ten pages from one publisher. Site-average word F1 rose to 0.9975. Trafilatura still recovered the AgStack guide more precisely. These pages are now part of the development set.

We used these pages to improve Spider. Check a fresh sample from your own sites before choosing a reader. The table gives each site equal weight.

| Sample | Reader and metric | Spider | Trafilatura 2.4 |
| --- | --- | ---: | ---: |
| [625 Russian news pages](benchmarks/ispras/RESULTS.md#compare-later-builds) | 0.45 prose text, word F1 | 0.8929 | 0.8652 |
| [191 newer news articles](benchmarks/publishers/PROSE.md#check-for-regressions-in-045) | 0.45 prose Markdown, word F1 | 0.9447 | 0.9233 |
| [1,171 older news pages](benchmarks/daniel/LAYOUTS.md) | 0.45 prose text, word F1 | 0.8226 | 0.8535 |

Spider 0.45 returned text on all 625 Russian pages. It scored higher than Trafilatura on 58 sites, lower on 28 and tied on 19. We reviewed errors on this sample and used them to change the reader. The [first comparison](benchmarks/ispras/RESULTS.md) shows how Spider performed before those changes. On older pages the [article reader](benchmarks/daniel/DEVELOPMENT.md) can keep useful text the prose reader drops.

For other replays, see the [article reader on 97 sites](benchmarks/publishers/FOLLOWUP.md), [Markdown panels](benchmarks/webmain/PANELS.md) and [Markdown layouts on 5,593 pages](benchmarks/regions/LAYOUTS.md).

For mixed layouts, [compare both Markdown readers on 388 known pages](benchmarks/reader_throughput/#which-pages-changed-in-056). On one logical CPU, Spider 0.56 processed 311.4 attempts per second and Trafilatura processed 17.0. After two passes, median retained memory was 53.4 MiB and 129.5 MiB respectively, using proportional set size. Both readers returned Markdown on all 388 pages. Mean word F1 was 0.8563 for Spider and 0.8623 for Trafilatura.

### Article text

On [292 articles from 47 held-out domains](benchmarks/unseen/), Spider 0.13 and 0.12 had identical F1 of 0.8829. Trafilatura 2.4 scored 0.9239. Spider matched the reference exactly on 47 pages and returned no article on 33. Trafilatura had 29 exact matches and no empty results. Check for missing articles before using a new site in production.

We froze Spider 0.6 before evaluating 134 new fixtures. Spider scored **0.9733 precision** and **0.9076 recall**. Trafilatura returned text on all 134 pages, with **0.9448 precision** and **0.9213 recall**. Spider abstained four times. The difference in F1 on this set is inconclusive.

| Corpus | Spider 0.6 F1 | Trafilatura 2.4 F1 | 95% interval for the difference |
| --- | ---: | ---: | ---: |
| [134 new Readability fixtures](benchmarks/readability/) | 0.9393 | 0.9329 | −0.0150 to +0.0282 |
| [1,018 multilingual pages](benchmarks/quality/) | 0.9331 | 0.9230 | +0.0011 to +0.0192 |
| [181 Scrapinghub articles](benchmarks/quality/) | 0.9787 | 0.9597 | +0.0105 to +0.0288 |

The last two sets informed development. On multilingual pages Spider dropped 75 more unwanted snippets than Trafilatura but missed seven more required ones. Five pages yielded no text and one reached a resource limit. Spider 0.9 reproduced the [recorded text and statuses](benchmarks/quality/replay-0.9.0.json) on all 1,333 pages. On the 181 saved articles, [six timed passes](benchmarks/quality/throughput-0.9.0.json) yielded 372.0 pages/s for Spider 0.9 and 49.6 for Trafilatura. Each Spider page started a process. Python reused its interpreter.

### Earlier comparisons for Spider 0.5

On [116 previously unseen articles](benchmarks/articles/), the first reader scored **0.9571 F1** against Trafilatura 2.4.0’s **0.9591**. After we reviewed the errors, Spider reached **0.9765** on those same pages. This led the 37 results we scored, including 34 archived outputs. Only the first measurement was blind. In the final local timing run, Spider processed 313 pages/s and Trafilatura 50. Each Spider invocation started a process. Python reused its interpreter. Neither reader fetched pages.

On [1,018 different pages in 28 languages](benchmarks/snippets/), Spider first scored **0.9006 F1** against Trafilatura’s **0.9230**. We used 388 of those pages to improve the reader. On the remaining 630, Spider improved from **0.9018** to **0.9144** and Trafilatura scored **0.9216**. Spider kept nine fewer unwanted passages but missed 33 more required ones. This test checks specific passages to keep or exclude. The first test compares full word sequences. The scores measure different things. Check a sample from your own sources, especially pages with little continuous prose.

| [Reader](benchmarks/snippets/readers/) | F1 on the 630 remaining pages | F1 on all 1,018 pages |
| --- | ---: | ---: |
| Trafilatura 2.4.0 (Python) | 0.9216 | 0.9230 |
| Blood Spider 0.5.0 (Blood) | 0.9144 | 0.9167 |
| Readeck Readability 2.1.3 (Go) | 0.8983 | 0.8971 |
| Mozilla Readability 0.6.0 (JavaScript) | 0.8969 | 0.8955 |

### Typed fields

In the [table test](benchmarks/columns.py), we changed every value, reversed three rows and tried all 24 orders of four numeric columns. Spider 0.4 returned 216 wrong values out of 288. With the same snapshot, 0.5 withheld those 216 by default. At `--recover-at 75` it returned all 288 correctly. This requires clear column labels and stable row identity. See [which tables qualify](docs/adaptive.md).

On the [16 schedule revisions](benchmarks/real_spider/schedules.md), Spider 0.5.0 returned 12 correct times at `--recover-at 75`, up from four in 0.3.0. It withheld four and returned no wrong times. Scrapling 0.5.4 with adaptive CSS returned six correct, six wrong and four missing times using its default relocation settings.

| Local fixture | Valid answers | Correct in 0.4 | Correct in 0.5 | Wrong in 0.5 |
| --- | ---: | ---: | ---: | ---: |
| [Catalog fields](benchmarks/#extraction-accuracy) | 96 | 96 | 96 | 0 |
| [Price changes](docs/adaptive.md#reproduce-the-offline-comparison) | 13 | 10 | 10 | 0 |
| [Rail platforms](benchmarks/real_spider/departures.md) | 12 | 9 | 11 | 0 |
| Rail platforms with a witness | 12 | 5 | 8 | 0 |

The rail pages were held back for 0.4 and used as regression cases for 0.5. A witness reduced coverage when the second selector disappeared or matched more than once. Both schemas rejected all six invalid cases. These synthetic tests cannot predict accuracy on a new site. Start with automatic recovery off and keep examples of costly mistakes.

## Earlier performance tests

The [HTTPS comparison](benchmarks/real_spider/) uses a local server, one active request, 26 requests per crawl and 720 checked titles. The medians include startup, output and exit across 11 fresh processes per client.

| Client | Time per crawl | Connections |
| --- | ---: | ---: |
| Spider 0.4.0 with `--https-pool` | 29.2 ms | 1 |
| Spider 0.3.0 with `--https-pool` | 31.3 ms | 1 |
| Spider 0.4.0 default | 502.5 ms | 26 |
| Spider 0.3.0 default | 521.8 ms | 26 |
| Scrapling 0.5.4 Spider | 1,373.0 ms | 1 |

The helper reuses a TLS connection. The default launches curl per request. Python imports and scheduler waits contribute to the Scrapling result. Network latency and browser rendering can change the ranking.

In [20 local batches of 128 seeds](benchmarks/throughput/), persistent workers processed 99.04 seeds/s with one slot and 148.01 with four. Starting a process per seed yielded 70.45 and 135.91 respectively. The four-slot advantage was less consistent. Persistent workers won 11 of 20 paired rounds.

On the saved HTML benchmark, Spider 0.4 parsed and read 1,000 titles in a warm median of 0.3564 ms. Go with goquery took 4.8039 ms and Scrapling took 7.3563 ms. This test uses local HTML and excludes network and browser time.

See [the measurements, exact workloads and reproduction commands](benchmarks/) for all six libraries, cold starts, p95 and raw samples. These workloads omit JavaScript and public network latency.
