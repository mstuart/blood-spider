# Blood Spider 0.27.0

## Choose a reader and a request window

See the [first run on 212 previously unscored pages](https://github.com/mstuart/blood-spider/blob/v0.27.0/benchmarks/webmain/PROSPECTIVE_RESULTS.md). Trafilatura led on Markdown word F1. The [144 local crawls](https://github.com/mstuart/blood-spider/blob/v0.27.0/benchmarks/refill_memory/RESULTS.md) show when a larger window helped and how much memory it used.

## Spend less time waiting for slow pages

For HTTP crawls that stream results, add [`--rolling`](https://github.com/mstuart/blood-spider/blob/v0.27.0/docs/rolling.md) to refill free connections across request windows. Output stays in discovery order. If a request fails, treat any rows already written as partial output.

For HTTPS, install the matching [`spider-pool` helper](https://github.com/mstuart/blood-spider/blob/v0.27.0/docs/https.md#refill-a-larger-https-window). A window can now include up to 64 pages, with at most 16 active requests. Windows above 16 have a combined body limit of 32 MiB before and after decompression. Start with smaller windows for large pages. Both new options are opt-in.

## Convert saved HTML from your application

The [Python, Node.js and Rust clients](https://github.com/mstuart/blood-spider/blob/v0.27.0/docs/integrations.md#keep-just-the-main-content-or-repair-saved-html) can keep just the main content as Markdown and repair common missing end tags before CSS or XPath queries. Use these options on a single document or in a batch.

With [`spider_read` over MCP](https://github.com/mstuart/blood-spider/blob/v0.27.0/docs/pages/guide.md#connect-an-mcp-client), pass HTML and choose Markdown, main-content Markdown, article text or collection text. This tool makes no network requests.

## Follow a frame when a page replaces it

[Browser waits](https://github.com/mstuart/blood-spider/blob/v0.27.0/docs/browser.md#authorize-assets-and-frames) can follow an iframe replacement under the original deadline. The replacement must still match the selector and be a direct child on the same origin. Spider never repeats a click or form action after the frame detaches.

## Read spreadsheets with blank cells

The [XLSX reader](https://github.com/mstuart/blood-spider/blob/v0.27.0/docs/documents.md) accepts blank inline string cells from openpyxl. A missing description no longer makes the entire worksheet fail. Duplicate addresses and malformed values still fail validation.
