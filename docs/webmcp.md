# Read pages from one origin over MCP

`./spider mcp` works offline with HTML supplied in tool calls. To allow GET requests, choose a site you control and start a separate server with an explicit origin.

```sh
./spider mcp --origin https://docs.example
```

Use a bare HTTP(S) origin, optionally with a port or trailing slash. Spider rejects credentials, paths, queries and fragments in this setting. The origin grants access to **all robots-permitted paths** sharing its scheme, host and effective port. Only choose a site where GET requests are safe and where the client may read all such pages. DNS resolution follows the host system and private addresses are possible. Keep secrets out of URLs. They can appear in process listings and results.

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

The existing `spider_extract` and `spider_compare` tools still take supplied HTML. Two additional tools accept absolute URLs.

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

The optional Node.js bridge forwards requests to the native MCP server. Build `./spider` in the repository root, install Node.js 24 and run the following commands there.

```sh
npm ci --prefix bridge --ignore-scripts
export SPIDER_MCP_TOKEN="$(openssl rand -hex 32)"
node bridge/server.mjs --http 8765
```

Connect a trusted MCP client to `http://127.0.0.1:8765/mcp` using Streamable HTTP and the header `Authorization: Bearer <token>`. Configure the client from the same protected environment without putting the token in a command line, log or checked-in file. Stop the server when you finish, then run `unset SPIDER_MCP_TOKEN`. The bridge binds only to IPv4 loopback, checks the Host header, rejects browser Origin headers, requires a bearer token and handles one active tool call at a time. Do not expose the listener through a public proxy. The client must accept JSON responses to POST requests. There is no persistent SSE stream.

Use `--origin https://docs.example` to add the two origin-limited native tools. Without `--http` the bridge uses stdio. The native CLI remains the simpler choice for offline extraction.

## Give an agent one browser plan

Choose an approved, read-only interaction ahead of time. Serve `examples` from the project root using `python3 -m http.server 8765 --bind 127.0.0.1 --directory examples`. With a working Chromium sandbox, start the bridge in a second terminal or configure your MCP client to launch it.

```sh
npm ci --prefix renderer --ignore-scripts
node bridge/server.mjs --plan examples/mcp-browser.json
```

Call `spider_browser` with `{"screenshot":true}`. The tool executes the saved plan in a fresh Chromium context. It returns the captured DOM and network report as JSON text, plus a PNG of the last page when requested. The caller can only choose whether to include the screenshot. URLs, waits, interactions and capture settings come from the startup plan. Session files and output paths are unavailable in bridge plans. Use the [browser CLI](../browser.md) for those features.

The bridge accepts up to ten browser calls per process and screenshots up to 2 MiB. The plan has its own origin, independent of `--origin`, and can trigger site actions. Review the entire plan before granting access. Treat returned HTML, screenshots and response data as untrusted and potentially sensitive. Run `node bridge/test.mjs` from the repository root to exercise both transports, authorization and a real browser capture on loopback.
