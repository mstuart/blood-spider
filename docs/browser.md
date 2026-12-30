# Capture a JavaScript application

Use a browser plan for a site you control or have permission to access. The live command runs external scripts, lets you interact with the page and saves the rendered DOM for extraction. For inline scripts in a saved page, use the [offline renderer](pages/guide.md#render-inline-javascript).

## Try it locally

Run from the repository root as a non-root user with Node.js 22 or later. Install the pinned Playwright dependency. Use system Chromium with a working sandbox, set `CHROMIUM_PATH` to a trusted executable or install a matching build with `renderer/node_modules/.bin/playwright-core install chromium`.

```sh
npm ci --prefix renderer --ignore-scripts
python3 -m http.server 8765 --bind 127.0.0.1 --directory examples
```

In a second terminal, run the [example plan](../examples/browser.json) from the repository root.

```sh
./spider browser examples/browser.json
./spider extract inventory.html --css h1
```

The page changes its heading to `In stock`. The plan waits for the loading marker to disappear, then creates `inventory.html` and a viewport screenshot in `inventory.png`. Choose fresh paths on the next run. You can also invoke the adapter directly with `node -- renderer/browser.mjs examples/browser.json`. All paths resolve from the working directory.

## Describe the interaction

Adapt this example to a permitted search form. The first page fills a field and waits for application data. The second opens a new tab in the same in-memory cookie and local storage session.

```json
{
  "timeoutMs": 30000,
  "block": ["media", "image", "font"],
  "capture": "text",
  "pages": [
    {
      "url": "https://example.com/search",
      "actions": [
        { "type": "#query", "text": "ink" },
        { "click": "button.search" },
        { "wait": ".loading", "state": "hidden" },
        { "wait": "article.result" },
        { "scroll": 3 },
        { "wait": "article.result:nth-of-type(5)" }
      ],
      "htmlPath": "results.html"
    },
    { "url": "https://example.com/recent" }
  ]
}
```

List one to ten absolute HTTP(S) URLs on the same origin, including scheme and port. Pages run sequentially. Each starts at DOMContentLoaded. Declare up to 32 actions per page. The plan accepts no JavaScript expressions.

| Action                            | Effect                                                                                             |
| --------------------------------- | -------------------------------------------------------------------------------------------------- |
| `{"wait":"h1","state":"visible"}` | Wait for the first CSS match. States are `visible` (default), `attached`, `hidden` and `detached`. |
| `{"type":"#query","text":"ink"}`  | Fill one editable element with up to 1,024 characters using Playwright's fill operation.           |
| `{"click":"button.search"}`       | Click one actionable element.                                                                      |
| `{"scroll":3}`                    | Scroll down 600 pixels per step at 100 ms intervals, up to 50 steps.                               |
| `{"load":"load"}`                 | Wait for `load`, `domcontentloaded` or `networkidle`.                                              |
| `{"waitMs":100}`                  | Pause for 1 to 5,000 ms.                                                                           |

Wait for a selector that indicates completed work. A quiet network can precede a delayed DOM update. Chromium reports offline network status because Spider supplies each allowed response separately. Applications that require online status, streaming, frames, POST or third-party assets may render incompletely.

## Read the results

Success writes a JSON object with a `pages` array to stdout. Each entry includes the final `url`, HTTP `status`, `blocked` request count, `scriptErrors` count and `network` array. Check both counts when reviewing a capture. The `html` field contains the serialized DOM unless the plan sets `htmlPath`, which returns that path and writes the DOM as UTF-8. Set `screenshotPath` for a PNG of the visible viewport. A failure returns a nonzero exit code with a short diagnostic on stderr. A file creation error may leave earlier outputs on disk.

- `block` defaults to `["media"]`. Choose from `image`, `font`, `media`, `stylesheet`, `script`, `xhr` and `fetch`. Use `[]` to permit all these types.
- `capture` defaults to `"off"`. Use `"metadata"` for a record of completed responses with URL, resource type, method, status and MIME type. Use `"text"` to include UTF-8 `body` strings for text, JSON and XML responses to XHR and fetch calls. The adapter omits API bodies over 512 KiB or beyond 2 MiB in aggregate and records `"omitted":"limit"`. Pending requests at page close may be absent.
- The plan deadline `timeoutMs` defaults to 30,000 ms with a maximum of 120,000 ms plus cleanup time. Limits include 256 KiB per plan, 256 intercepted requests in total, 12 document requests per page, 4 MiB per decoded response, 32 MiB of decoded responses, 2 MiB of DOM per page and 8 MiB of JSON output. These bounds do not cap Chromium's memory use.

## Reuse a private session

Each invocation starts fresh by default. To name a session, add `"session": {"savePath": "shop.json"}` to the top level of a plan. On a later run, set `"session": {"loadPath": "shop.json", "savePath": "shop-next.json"}`. Either path is optional. The snapshot holds exact-host, unpartitioned cookies and local storage for the plan's origin. Other browser data, including IndexedDB and session storage, is excluded.

Treat snapshots as credentials. Use a private directory outside the repository. On Linux the loader requires an owner-only regular file owned by the current user, with one hard link and no final symlink. It rejects other origins and files over 1 MiB. Outputs are created exclusively with owner-only permissions. Existing files are never overwritten. Reports omit cookie headers, but page content, screenshots, query strings and API bodies can contain secrets.

## Network boundaries

Spider reads `/robots.txt` without cookies and applies `BloodSpider` rules, including crawl delay, before requesting pages and assets. A 404 or 410 means there are no rules. Other unsuccessful robots checks stop the plan. The sandboxed Chromium context stays offline. Node issues only same-origin GET requests and checks each redirect destination. Service workers, WebSockets, downloads and subframes are disabled. Only run trusted plans and URLs. GET requests can still change application state. Local and private addresses are usable, and URL checks cannot prevent DNS changes. Use network isolation for sensitive environments.

Run `python3 scripts/browser.py ./spider` or `python3 scripts/browser.py --adapter-only` to check real redirects, scripts, API calls, sessions, output files and blocked requests against two loopback servers.
