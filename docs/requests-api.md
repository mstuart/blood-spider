# Send a request from Blood

Build a `spider.Request` in memory and call `spider.request(req)?` to get a `spider.Response`. Check the HTTP status before reading the body. You can parse the same response as HTML or JSON, or use its UTF-8 text directly.

Use only destinations and upload paths you trust. Spider permits loopback and private IP addresses. A request can change server data, send local files, and update a cookie jar.

## Read an HTML page

Use Blood 0.0.27 and curl 8.4 or later. Declare both `spider` and `http` as dependencies, as in the [example manifest](../examples/requests/package.blood). The example uses a workspace path for Spider. The request needs `std.sys.Process`, `std.sys.Clock`, `std.sys.Fs`, and `http.Client`. Wire the HTTP client in your entry point for robots checks. Spider sends the explicit request through curl.

This program takes a URL as its first argument. It prints the first heading and returns exit code 1 if the server responds with an error status or the page has no heading.

```blood
namespace requests

pub fn main() -> u8 needs { std.sys.Env, std.sys.Stdio, std.sys.Process, std.sys.Fs, std.sys.Clock,
    std.sys.Net, std.sys.Poll, std.sys.Random, std.sys.Dns } {
    let url = std.sys.Env.arg(0) ?? return 2
    let req = spider.Request { url }
    let reply = provide { spider.Network, http.Client.Reactor(spider.pool_config()) } {
        spider.request(req) ?? return 2
    }
    if !reply.ok() { return 1 }
    let doc = reply.document() ?? return 2
    let titles = doc.css("h1::text") ?? return 2
    if titles.is_empty() { return 1 }
    std.sys.Stdio.write_out_no_sigpipe("${titles[0]}\n") ?? return 2
    0
}
```

Each call to `reply.document()?` parses the body. Keep the returned [Document](prepared.md) to run multiple queries on one HTML tree.

## Submit a form and read JSON

In the program above, replace the request declaration with this form. Pass raw field names and values. Spider URL-encodes the query parameters and form body separately.

```blood
let req = spider.Request {
    url,
    method: .Post,
    params: [spider.RequestField { name: "lang", value: "en" }],
    headers: [spider.RequestField { name: "Accept", value: "application/json" }],
    body: .Form([spider.RequestField { name: "query", value: "field notes" }]),
}
```

After the status check, replace the HTML parsing and output with the following lines to read a JSON result count.

```blood
let data = reply.json() ?? return 2
let total = data.get("total") ?? return 2
let count = total.as_u64() ?? return 2
std.sys.Stdio.write_out_no_sigpipe("$count\n") ?? return 2
0
```

Use `.Json(value)` to send a `std.json.Value`, `.Text(text)` for literal text, or `.Multipart(parts)` for a JSON array of [upload parts](request.md#upload-files). The default body is `.Empty`. Only `.Post`, `.Put`, `.Patch`, and `.Delete` accept bodies.

## Validate and send

Call `req.validate()?` for an offline check or `spider.parse_request(text)?` to convert a [JSON request plan](request.md) into a validated request. Both return `InputError` on failure. Neither opens a file or contacts the server. Spider validates again when you send the request, then checks the cookie jar and reads any uploads. The [consumer tests](../examples/client/request_tests.blood) show how to check options offline.

The [plan options](request.md#plan-options) also apply in Blood. Query, header, and form lists each accept up to 128 distinct names. Header names are case insensitive. The encoded body limit is 1 MiB. The response limit defaults to 2 MiB and can be lowered with `max_bytes`.

With `follow_redirects: .None`, only `.Get` and `.Head` follow redirects. Set `.Some(false)` to inspect the first redirect or `.Some(true)` to follow same-origin redirects on a write. A 307 or 308 can resend the body. Spider checks robots rules before each destination and never retries a failed write. Check the server before repeating a timed-out write.

## Handle the result

`spider.request` reports `CrawlError` for invalid options, blocked destinations, failed transfers, and unsupported responses. An HTTP 404 or 503 returns a response. The `ok()` method recognizes statuses from 200 through 299. Spider rejects partial responses (206).

- `url`, `method`, and `status` describe the final request and response. `redirects` counts followed hops.
- `header_values("X-Item")` returns all values or an empty vector. `headers` contains a JSON object of lowercase names and arrays. Spider removes Set-Cookie and Set-Cookie2. URLs, other headers, and bodies can still contain secrets.
- `text` holds UTF-8 content. HEAD returns empty text. `document()` reports `ExtractError`. `json()` reports `InputError` and rejects duplicate keys, nesting beyond 16 levels, objects with more than 128 keys, and arrays with more than 1,000 items.

To try the [native example](../examples/requests/src/main.blood) against a temporary loopback service, run these commands from the repository root. The second command prints `Native request API checks passed` on success.

```sh
blood pkg fetch
python3 scripts/request_api.py
```
