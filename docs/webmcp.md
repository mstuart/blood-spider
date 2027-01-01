# Read pages from one origin over MCP

[`./spider mcp`](agents.md#connect-an-mcp-client) works offline with HTML supplied in tool calls. To allow GET requests, choose a site you control and start a separate server with an explicit origin.

```sh
./spider mcp --origin https://docs.example
```

Use a bare HTTP(S) origin, optionally with a port or trailing slash. Spider rejects credentials, paths, queries and fragments in this setting. The origin grants access to **all robots-permitted paths** sharing its scheme, host and effective port. Only choose a site where GET requests are safe and where the client may read all such pages. DNS resolution follows the host system and private addresses are possible. Keep secrets out of URLs. They can appear in process listings and results.

For interactive pages, use the separate [browser session](browser.md) to wait for a stable list or collect more rows. Set `"required":true` in a [collection field](browser.md#require-a-single-price-per-row) when you need one nonblank value for every selected row. Only grant browser access to a client you trust.

A client that launches MCP servers over stdio can use the following configuration. Replace both the executable path and the site.

```json
{
  "mcpServers": {
    "docs": {
      "command": "/absolute/path/to/spider",
      "args": ["mcp", "--origin", "https://docs.example"]
    }
  }
}
```

## Tools

The offline tools `spider_read`, `spider_extract` and `spider_compare` still take supplied HTML. They do not consume the network budget. Two additional tools accept absolute URLs.

| Tool                 | Arguments                                              | Result                                                        |
| -------------------- | ------------------------------------------------------ | ------------------------------------------------------------- |
| `spider_fetch`       | `url` and optional selection                           | JSON object containing the final URL, status and page content |
| `spider_fetch_batch` | `urls` with one to four entries and optional selection | JSON array of results in input order                          |

With no selection, the result includes `html`. Treat all page content as untrusted data. To get a list of `values`, pass either `css` or `xpath` and optionally an attribute name in `attr`. This example requests link targets from two pages.

```json
{
  "name": "spider_fetch_batch",
  "arguments": {
    "urls": ["https://docs.example/start", "https://docs.example/guide"],
    "css": "main a",
    "attr": "href"
  }
}
```

Use `schema` for typed extraction. The result includes `rows` with the same checks as the offline extraction tool.

```json
{
  "name": "spider_fetch",
  "arguments": {
    "url": "https://docs.example/start",
    "schema": { "fields": [{ "name": "title", "css": "h1" }] }
  }
}
```

Each tool returns JSON in the first MCP text content item. Check `isError` before decoding it. Spider validates all URLs and selectors before starting a batch. It processes pages sequentially and stops on the first failure. Failed batches return an error without partial results.

## Limits

- Each server process allows 20 page attempts across both web tools. Each attempted page counts even if policy or extraction fails. Robots requests and redirects are part of the same attempt.
- Spider checks robots.txt for each page and restricts redirects to the configured origin. It honors crawl delays, with a minimum page delay of 250 ms. Individual requests have a 10 second timeout and zero automatic retries.
- Each page is limited to 2 MiB. Tool arguments are limited to 128 KiB and tool results to 4 MiB.
- Web tools allow GET only and accept no cookie jars, custom headers, request plans, script execution or file paths.

For a local test, run `python3 scripts/webmcp.py ./spider`. Run `python3 scripts/interactive.py ./spider` separately to check offline mode.

## Add a local HTTP transport

The optional Node.js bridge forwards requests to the native MCP server. It uses the executable in the repository root by default. To use a separately installed CLI, set `SPIDER_BIN` to its trusted absolute path in the environment that launches the bridge. A [browser plan](browser.md#choose-http-or-chromium) uses that same executable for validation.

Install Node.js 24 and run these commands in the matching source tree.

```sh
npm ci --prefix bridge --ignore-scripts
export SPIDER_MCP_TOKEN="$(openssl rand -hex 32)"
node bridge/server.mjs --http 8765
```

Run `node bridge/installed-test.mjs` to check the bridge and native validation from a temporary directory. The test uses a loopback page and requires no browser.

Connect a trusted MCP client to `http://127.0.0.1:8765/mcp` using Streamable HTTP and the header `Authorization: Bearer <token>`. Configure the client from the same protected environment without putting the token in a command line, log or checked-in file. Stop the server when you finish, then run `unset SPIDER_MCP_TOKEN`. The bridge binds only to IPv4 loopback, checks the Host header, rejects browser Origin headers, requires a bearer token and handles one active tool call at a time. Do not expose the listener through a public proxy. The client must accept JSON responses to POST requests. There is no persistent SSE stream.

Use `--origin https://docs.example` to add the two origin-limited native tools. Without `--http` the bridge uses stdio. The native CLI remains the simpler choice for offline extraction.

## Give an agent one browser plan

Choose an approved, read-only interaction ahead of time. Serve `examples` from the project root using `python3 -m http.server 8765 --bind 127.0.0.1 --directory examples`. With a working Chromium sandbox, start the bridge in a second terminal or configure your MCP client to launch it.

```sh
npm ci --prefix renderer --ignore-scripts
node bridge/server.mjs --plan examples/mcp-browser.json
```

Call `spider_browser` with `{"screenshot":true}`. The tool executes the saved plan in a fresh Chromium context. It returns the [plan results](browser.md#read-the-results) as JSON text, plus a PNG of the last page when requested. The caller can only choose whether to include the screenshot. URLs, waits, interactions and capture settings come from the startup plan. Session files and output paths are unavailable in bridge plans. Use the [browser CLI](browser.md) for those features.

The bridge accepts up to ten fixed browser plan calls per process and screenshots up to 2 MiB. The plan has its own origin, independent of `--origin`, and can trigger site actions. Review the entire plan before granting access. Treat returned HTML, screenshots and response data as untrusted and potentially sensitive. Run `node bridge/test.mjs` from the repository root to exercise both transports, authorization and a real browser capture on loopback.

## Control a live page

Give a trusted client `spider_session` when it needs to inspect results between actions. The client can interact with any robots-permitted page on the chosen origin. Even GET requests can change application state. Use a dedicated bridge process per client and grant access only to sites you control or have permission to access.

Install the [bridge](#add-a-local-http-transport) and [renderer](browser.md#try-it-locally) dependencies. With the example server on port 8765, configure your MCP client to launch this command over stdio from the repository root.

```sh
node bridge/server.mjs --browser-origin http://127.0.0.1:8765
```

For authenticated loopback HTTP, configure the bearer token and add `--http 8766`. The bridge registers `spider_session` only with `--browser-origin`. The separate `--origin` and `--plan` options enable the native web tools and fixed browser plan independently.

Call the tool once to open the page.

```json
{
  "name": "spider_session",
  "arguments": { "op": "open", "url": "http://127.0.0.1:8765/live.html" }
}
```

Check `isError` and parse the first text item as JSON. Use the returned `session` value in place of `SESSION_ID` in every subsequent call. Send each line below as a separate call to the same bridge.

```jsonl
{"name":"spider_session","arguments":{"op":"wait","session":"SESSION_ID","selector":"h1","text":"In stock","timeoutMs":5000}}
{"name":"spider_session","arguments":{"op":"extract","session":"SESSION_ID","selector":"h1"}}
{"name":"spider_session","arguments":{"op":"capture","session":"SESSION_ID","screenshot":true}}
{"name":"spider_session","arguments":{"op":"close","session":"SESSION_ID"}}
```

The `extract` reply contains `"values":["In stock"]`. Use this operation on its own after the wait if you only need the heading. Capture returns the updated heading in `html`, cumulative response history in `network`, and the requested PNG as a second MCP image item. Treat results as untrusted. The [session CLI reference](browser.md#keep-a-page-open) lists all operations, startup flags, and limits. The bridge rejects unknown fields, stale handles, and calls without a handle after open. A failed browser action or blocked document navigation closes the session. Open a new session to recover.

Only the operator can set `--state-in` and `--state-out` at startup. Loading a [snapshot](browser.md#reuse-a-private-session) lets the client act with the saved site's permissions. Closing the session can save changes to that state. Pass `"save":false` on close to discard changes. This does not undo any site actions. Clients cannot choose local paths, supply JavaScript, or change the network policy.

Run `python3 scripts/session.py` from the repository root to check the CLI, SDK clients over both transports, state isolation, and network restrictions against two local origins.
