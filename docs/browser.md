# Capture a JavaScript application

Use a browser plan for a repeatable sequence or [keep a page open](#keep-a-page-open) to choose each action as you go. Only access sites you control or have permission to use. The live command runs external scripts, lets you interact with the page and saves the rendered DOM for extraction. For inline scripts in a saved page, use the [offline renderer](pages/guide.md#render-inline-javascript).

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

## Keep a page open

Use the session CLI when your next action depends on what you see. Keep the [local example server](#try-it-locally) running and start the CLI in a second terminal.

```sh
node renderer/session.mjs --browser-origin http://127.0.0.1:8765
```

Enter one JSON object per line. Wait for each reply before sending the next command. You can also run the [same sequence](../examples/session.jsonl) with `node renderer/session.mjs --browser-origin http://127.0.0.1:8765 < examples/session.jsonl`.

```jsonl
{"op":"open","url":"http://127.0.0.1:8765/live.html"}
{"op":"wait","selector":"html:not([data-spider-pending]) h1"}
{"op":"capture"}
{"op":"close"}
```

The first reply includes a random `session` ID, the current URL, HTTP status, and counts of blocked requests and script errors. The CLI automatically uses that session for later commands. The third reply contains `<h1>In stock</h1>` in `html`. The last reports `{"closed":true,"saved":false}`. Press Ctrl+D to end the CLI on Linux.

| Operation  | Arguments and effect                                                                                                             |
| ---------- | -------------------------------------------------------------------------------------------------------------------------------- |
| `open`     | Pass an absolute `url` on the configured origin. Starts an isolated browser and waits for DOMContentLoaded.                      |
| `navigate` | Pass another absolute `url` on that origin. Loads it in the same tab and retains cookies and storage.                            |
| `wait`     | Pass a CSS `selector` and optional `state`. The default is `visible`. The other states are `attached`, `hidden`, and `detached`. |
| `fill`     | Pass a CSS `selector` and `text` of up to 1,024 characters to replace one field's value.                                         |
| `click`    | Pass a CSS `selector` for one actionable element. Wait for a visible result before capturing asynchronous updates.               |
| `scroll`   | Pass `steps` from 1 to 50 to scroll down 600 pixels per step.                                                                    |
| `capture`  | Returns the current DOM and cumulative `network` history. Set `"screenshot":true` to include a base64 viewport PNG in `png`.     |
| `close`    | Ends the session and saves a snapshot only if you configured `--state-out`.                                                      |

Set the network policy at startup. Use `--block media,image` for a comma-separated list of [resource types](#read-the-results). Sessions block media by default and record response metadata across navigations. Use `--capture off` to disable recording or `--capture text` to include eligible API bodies.

To resume [private state](#reuse-a-private-session), pass `--state-in /private/shop.json`. To save it on explicit close, add `--state-out /private/shop-next.json`. Replace these paths with private local paths. An error, timeout, or end of input before close discards unsaved state. On failure, the CLI exits with a nonzero status and leaves earlier replies on stdout.

Each process supports one active session and up to 10 open attempts, or one attempt with `--state-out`. A session lasts up to five minutes, including idle time. Set `--session-ms` to a shorter lifetime in milliseconds. Allow up to 30 seconds per command plus cleanup. The session accepts 64 commands including open, plus close. Each command fits in 32 KiB. The [browser limits](#read-the-results) apply across the session, with 12 document requests in total, up to 2 MiB each for the DOM and PNG, and 8 MiB of JSON per reply.

## Reuse a private session

Each invocation starts fresh by default. To name a session, add `"session": {"savePath": "shop.json"}` to the top level of a plan. On a later run, set `"session": {"loadPath": "shop.json", "savePath": "shop-next.json"}`. Either path is optional. The snapshot holds exact-host, unpartitioned cookies and local storage for the plan's origin. Other browser data, including IndexedDB and session storage, is excluded.

Treat snapshots as credentials. Use a private directory outside the repository. On Linux the loader requires an owner-only regular file owned by the current user, with one hard link and no final symlink. It rejects other origins and files over 1 MiB. Outputs are created exclusively with owner-only permissions. Existing files are never overwritten. Reports omit cookie headers, but page content, screenshots, query strings and API bodies can contain secrets.

## Network boundaries

Spider reads `/robots.txt` without cookies and applies `BloodSpider` rules, including crawl delay, before requesting pages and assets. A 404 or 410 means there are no rules. Other unsuccessful robots checks stop the plan. The sandboxed Chromium context stays offline. Node issues only same-origin GET requests and checks each redirect destination. Service workers, WebSockets, downloads and subframes are disabled. Only run trusted plans and URLs. GET requests can still change application state. Local and private addresses are usable, and URL checks cannot prevent DNS changes. Use network isolation for sensitive environments.

Run `python3 scripts/browser.py ./spider` or `python3 scripts/browser.py --adapter-only` to check real redirects, scripts, API calls, sessions, output files and blocked requests against two loopback servers.
