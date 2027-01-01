# Moving a scraping workflow to Blood Spider

This comparison uses [Scrapling 0.5.4](https://github.com/D4Vinci/Scrapling/tree/5ada7ab81b4e82423b78b95f71a716182730f8b8) and Blood Spider 0.62.0. Port the data contract first, then test the fetcher against a site you control. The APIs, scheduling models and failure semantics differ.

| Workflow | Blood Spider entry point | Scope |
| --- | --- | --- |
| Share work across processes | [Frontier](docs/frontier.md) | Use `frontier changes` for resumable synchronization. One local SQLite coordinator, canonical URL deduplication, expiring leases, CPU and memory feedback and per-origin batches. Use `frontier requeue` for transient errors. Remote workers need a trusted channel. |
| Render only when necessary | [Automatic plans](docs/browser.md#choose-http-or-chromium) | Probe HTML with a native selector first. A shortfall triggers Chromium. A browser pool can reuse a process while isolating plans. Use `waitApi` to wait for a declared response projection. |
| Extract from mixed file types | [Document readers](docs/documents.md) | Python adapters handle PDF text, OOXML files, XML, XPath 1.0, CSS, multilingual text and schema suggestions. Enable [local English OCR](docs/documents.md#read-scanned-pdf-pages) for PDF pages without text. Review any recognized text. |
| Monitor workers | [Operations](docs/operations.md) | Local dashboard, Prometheus, OpenTelemetry and trusted Python export plugins. |
| Use an editor or client | [Integrations](docs/integrations.md) | VS Code inspector and CLI clients for Python, Node.js and Rust. Each client supports typed rows, saved layouts and a persistent extraction session. |
| Read a list of strings | [`extract --values`](docs/pages/api.md) | Project CSS or XPath matches without row diagnostics. |
| Convert many pages | [`batch article`, `batch prose` and `batch markdown`](docs/pages/api.md#process-saved-pages-in-a-batch) | Keep a single process open and send JSON strings over stdin. |
| Follow a custom attribute | [`--follow-attr`](docs/filters.md#follow-a-custom-attribute) | Read a destination such as `data-url` on matching elements. |
| Recheck stored pages | [Offline export](docs/offline.md) and [schema coverage](docs/audit.md) | Validate a partial journal and test new selectors with no browser, network, or active session. |
| Retain separate items with matching prices | [Keyed collections](docs/browser.md#collect-rows-by-key) | Read multiple fields together. Compare observations by key and report conflicting values. |
| Resolve disagreements between seeds | [Pipeline](docs/pipeline.md) | Quarantine disputed keys and inspect their sources and values in a separate review stream. |
| Avoid a redundant download | [Conditional requests](docs/refresh.md) | Revalidate a private page cache with ETag and Last-Modified. Read change flags and use the cached body on 304. |
| Filter before scheduling | [Link filters](docs/filters.md) | Keep or exclude path prefixes. Remove known tracking keys before deduplication. |
| Send a typed request | [HTTP from Blood](docs/requests-api.md) | Build requests and read headers, JSON or HTML without a plan file. |
| Continue a long crawl | [Journals](docs/journal.md) | Replay saved pages and continue queued visits. Count failed requests and return partial results in discovery order. |
| Reuse native readers | [Prepared contracts](docs/prepared.md) | Compile selectors once and share a parsed document between readers. |
| Find records before writing selectors | [discover](docs/discover.md) | Review table headers, structured data, cards and field evidence. Follow one unambiguous next link per page with `crawl --paginate`. |
| Reuse approved layouts | [learn](docs/memory.md) | Review two to eight snapshots. Recover only supported matches for the same key. |
| Read a growing list | [browser](docs/browser.md) | Wait for stable counts, collect by scrolling or clicking, and inspect open shadow roots. Closed roots remain inaccessible. |
| Read a list of short linked entries | [Collection reader](docs/collections.md) | Native, batch, crawl and journal modes. Use a schema to preserve a separate record ID for each entry. |
| Extract article text | [article](docs/articles.md) | Return title, body, author, date and canonical URL. Stream stories with `crawl --articles --stream`. |
| Read structured data | [jsonld](docs/jsonld.md) | Filter inline JSON-LD by type and trace each result to a script and pointer. No remote context resolution. |
| Parse once and reuse the DOM | [Document](docs/query.md) | HTML, CSS, attribute and text projections, traversal, regex, similarity, generated selectors, subtree removal and HTML serialization. Native XPath supports a subset. [Full XPath 1.0](docs/xpath.md) runs separately with lxml. |
| Debug an extraction | [inspect](docs/inspect.md) | Export a self-contained HTML report with native checks. Preview CSS and XPath against inert markup in the browser. |
| Detect selector drift | [Record and replay](docs/pages/guide.md#review-a-change) | [Element and container markers](docs/adaptive.md), nearby label checks and independent witnesses. The CLI holds replacements for review unless you [opt into recovery](docs/pages/guide.md#accept-a-replacement-automatically). Snapshots are local JSON files. |
| Read a static document | [fetch](docs/pages/api.md#network-and-crawl-options) | HTTP(S), same-origin redirects, retry delays, robots policy and cookie files. Native HTTP pools connections. The [optional HTTPS worker](docs/https.md) reuses TLS connections. Cookies and request plans use curl. |
| Work with an API | [request](docs/request.md) | Six HTTP methods, custom headers, query parameters, JSON, forms, bounded multipart file uploads and UTF-8 bodies. The client does not retain a connection pool across CLI calls. |
| Render a saved page | [Offline renderer](docs/pages/guide.md#render-inline-javascript) | Inline JavaScript in Chromium with external loads blocked. |
| Automate a live page | [browser](docs/browser.md) | Waits for text, attributes and control states. Supports clicks, typing, key presses, hover, selection, checkboxes, scrolling, navigation, reload, in-page extraction, cookie and local storage sessions, screenshots and bounded fetch/XHR capture. [Interactive sessions](docs/browser.md#keep-a-page-open) retain the active page across calls. The live adapter permits same-origin GETs by default. Plans can authorize specific asset origins and same-origin frames. Cross-origin frames, live sockets and form POSTs remain unavailable. |
| Schedule work | [crawl](docs/pages/guide.md#crawl-one-origin) and [run](docs/jobs.md) | Breadth-first batches, retries, adaptive delays, link selection and checkpoints for a single crawl. Multi-seed plans schedule one seed at a time by priority with named sessions and row filters. The [Python pipeline](docs/pipeline.md) adds reusable processes, live queue updates, SQLite leases, middleware and a loopback coordinator for remote workers. |
| Build a custom spider | [open_crawl and next_page](docs/pages/guide.md#stream-each-page) | Pull pages from Blood and run application logic between batches. Streams release completed batches unless checkpoint replay needs them. Use `open_session` to own an HTTPS worker. Implement [lifecycle hooks](examples/hooks/) on your own state type for page edits, filters, counters and early termination. The optional pipeline processes seeds and rows. Python callbacks for every link need adaptation. |
| Start from a feed | [seeds](examples/import/) | Local sitemap and index files, RSS, Atom and CSV. Review imported URLs before scheduling them. Use `--alternates` to include hreflang URLs. Sitemap indexes return links for review. The importer does not recursively fetch them. |
| Export a storefront | [catalog](examples/storefront/) | Walk a public Shopify-compatible collection feed and deduplicate product variants. The store must expose the expected JSON endpoints. |
| Save results | [Export formats](docs/pages/api.md#exit-codes-and-output) | JSON, streaming JSONL, CSV, XML, Markdown tables and document Markdown. Check the exit code even after receiving rows. |
| Inspect data from a terminal | [shell](docs/pages/guide.md#explore-a-page-interactively) | CSS, XPath and JSON queries on a single page. The shell has no embedded programming language. |
| Integrate with an agent | [MCP](docs/agents.md#connect-an-mcp-client) and [skill](agent-skill/SKILL.md) | Three tools read, extract, and compare supplied HTML over stdio. An [explicit origin](docs/webmcp.md) adds single and batch GET tools. The optional bridge serves authenticated Streamable HTTP on loopback and runs a fixed browser plan with a screenshot on request. The [session tool](docs/webmcp.md#control-a-live-page) can keep a page open within a configured origin. It accepts a fixed set of actions. |

Blood Spider does not implement identity rotation, browser fingerprint impersonation, challenge solving or access-control bypass. Use documented APIs or obtain permission when a site restricts automated access.

## Check a port

1. Save a representative page and define a keyed [schema](examples/product.json). Add a second selector for fields that have independent evidence.
2. Run `./spider extract page.html --schema fields.json`. Compare each typed value and the result count with your existing implementation.
3. Record a verified page and run `./spider test baseline.json --against changed.html` on a second version. Include a case where a selector still matches the wrong value.
4. Verify network policies with a small page limit. Measure a real workload before sizing workers. The [benchmark suite](benchmarks/) separates CSS extraction from total crawl time.
