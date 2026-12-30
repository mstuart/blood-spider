# Send a request from a JSON file

For an application that builds requests in memory, see [the Blood request and response API](requests-api.md).

Use this command for a service you control. A plan can upload local files, change server data and update a local cookie file. Review plans before running them. Private network and loopback URLs are supported.

Save the following as `plan.json` and replace the example URL with your endpoint.

```json
{
  "url": "https://shop.example/api/search",
  "params": { "lang": "en" },
  "method": "POST",
  "headers": { "Accept": "application/json" },
  "json": { "query": "field notes", "page": 1 },
  "cookies": "shop.cookies"
}
```

```sh
umask 077
./spider request plan.json > response.json
```

A successful transfer writes one JSON object with a trailing newline. Check the status before using the response. A 404 or 503 still returns a response and exits successfully. Policy violations, invalid plans and failed transfers exit with code 2.

```json
{
  "url": "https://shop.example/api/search?lang=en",
  "method": "POST",
  "status": 200,
  "headers": { "content-type": ["application/json"] },
  "text": "{\"total\":2}",
  "redirects": 0
}
```

The URL and method describe the final request. Headers use lowercase keys and lists of values. Spider removes Set-Cookie and Set-Cookie2. Treat the entire result as sensitive since URLs, response headers and bodies can still contain secrets. The text field contains the UTF-8 body without HTML parsing or whitespace changes. HEAD returns an empty string. Binary responses, partial responses (206) and nonidentity content encodings are unsupported.

## Upload files

Use `multipart` to send files and text fields together. For example, this plan uploads a CSV file with a caption. Set the URL to your own endpoint and run the plan from the directory containing `sales.csv`.

```json
{
  "url": "https://shop.example/api/import",
  "method": "POST",
  "multipart": [
    { "name": "caption", "text": "March sales" },
    {
      "name": "report",
      "path": "sales.csv",
      "filename": "march.csv",
      "content_type": "text/csv"
    }
  ]
}
```

Each part needs a `name` and either `text` or a local `path`. For files, `filename` defaults to the last path component and `content_type` defaults to `application/octet-stream`. Repeat a name to send several files under the same field. Spider sets the request Content-Type and boundary automatically.

- Review every path before running a plan. Spider resolves relative paths from the working directory, reads regular files once and rejects a symbolic link at the final path component. A text value starting with `@` stays literal.
- Use 1 to 16 parts. The 1 MiB limit includes the file bytes, text and multipart framing. Files may contain arbitrary binary data.
- Use ASCII letters, digits, dots, underscores, plus signs and hyphens for names and filenames. Each name can occupy up to 128 bytes. Use a plain media type such as `image/png` without parameters.
- Uploads follow the same robots rules as other requests. Redirects are off by default. Enabling redirects can send the file again to a permitted path on the same origin after a 307 or 308. Spider never retries a failed write.

## Plan options

Only `url` is required. Use a UTF-8 JSON object up to 1 MiB. Unknown fields and duplicate keys are errors.

| Field            | Default               | Meaning                                                                                                           |
| ---------------- | --------------------- | ----------------------------------------------------------------------------------------------------------------- |
| url              | Required              | Absolute HTTP(S) URL without credentials. Maximum 8192 bytes after query encoding.                                |
| method           | GET                   | GET, HEAD, POST, PUT, PATCH or DELETE.                                                                            |
| params           | Empty                 | Object of string values to append as URL-encoded query pairs.                                                     |
| headers          | Empty                 | Object of string values, up to 32 KiB of names and values. Omit Content-Type for multipart requests.              |
| text             | Omitted               | Literal UTF-8 text without NUL bytes. The default media type is text/plain.                                       |
| json             | Omitted               | Any JSON value serialized as application/json.                                                                    |
| form             | Omitted               | Object of string values sent as application/x-www-form-urlencoded.                                                |
| multipart        | Omitted               | Ordered array of text and file parts for multipart/form-data.                                                     |
| cookies          | Empty                 | Private Netscape cookie jar to read and update, up to 1 MiB. Use the same path in later plans to reuse a session. |
| follow_redirects | True for GET and HEAD | Enable same-origin redirects for this request. Defaults to false for writes.                                      |
| max_redirects    | 5                     | Maximum hops from 0 through 5. Exceeding the limit fails the request.                                             |
| timeout_ms       | 15000                 | Per-attempt deadline from 1 through 120000 ms.                                                                    |
| delay_ms         | 250                   | Minimum delay before page requests from 0 through 60000 ms. A longer robots delay takes precedence.               |
| retries          | 2                     | Additional attempts from 0 through 5 for transient GET and HEAD failures only.                                    |
| max_bytes        | 2097152               | Response body limit from 1 byte through 2 MiB.                                                                    |

Choose at most one body field on POST, PUT, PATCH or DELETE. The encoded body can occupy up to 1 MiB. Header names accept ASCII letters, digits and hyphens. Spider reserves host, routing, connection, framing, cookie, encoding and user-agent headers. It rejects control characters and case-insensitive duplicates. Use HTTPS for secrets and protect plan files and cookie jars with mode 0600. Request URLs, custom headers and bodies reach curl through stdin. File paths may appear in process listings.

Spider fetches robots.txt without custom headers or cookies and checks the policy before each destination. A followed 303 changes the method to GET except for HEAD. A followed 301 or 302 changes POST to GET. Other followed redirects preserve the method and body, including 307 and 308. Custom headers persist across same-origin redirects. A timeout after sending a write leaves its outcome uncertain. Check the server before repeating it.

In Blood, call `spider.request_from_file(path)?` with Process, Clock and Fs capabilities. To run the local HTTP tests, use `python3 scripts/request.py ./spider`.
