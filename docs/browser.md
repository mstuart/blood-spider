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

To read just the inventory heading, save this plan as `stock.json` and run `./spider browser stock.json` with the [local example server](#try-it-locally) running.

```json
{
  "pages": [
    {
      "url": "http://127.0.0.1:8765/live.html",
      "includeHtml": false,
      "actions": [
        { "wait": "h1", "text": "In stock", "timeoutMs": 5000 },
        { "extract": "h1" }
      ]
    }
  ]
}
```

Look for `["In stock"]` in `pages[0].extractions[0].values`. The heading exists while the page is still loading, so waiting for a visible `h1` alone could return `Checking stock`.

List 1 to 10 pages with absolute HTTP(S) URLs on the same origin, including scheme and port. Spider opens each page in a new tab and starts its actions at DOMContentLoaded. Tabs run sequentially and share cookies and local storage. Use `navigate` within a page to keep its tab and session storage. Each page accepts up to 32 actions. Selectors use CSS and can contain up to 2,048 characters. Actions accept no JavaScript expressions.

### Interact with controls

For a search form, adapt the following `actions` array to the site's controls. It waits for the application to enable the button and mark the results as ready before reading links.

```json
[
  { "type": "#query", "text": "ink" },
  { "hover": "#filters" },
  { "select": "#color", "value": "blue" },
  { "check": "#in-stock", "checked": true },
  { "wait": "button.search", "state": "enabled" },
  { "click": "button.search" },
  { "wait": "#results", "attr": "data-status", "value": "ready" },
  { "extract": "#results a", "attr": "href", "limit": 10 }
]
```

Target one element for each control action. Use a separate `wait` for asynchronous changes after an interaction.

| Action                                      | Effect                                                                                                      |
| ------------------------------------------- | ----------------------------------------------------------------------------------------------------------- |
| `{"type":"#query","text":"ink"}`            | Replace a field's value with up to 1,024 characters.                                                        |
| `{"click":"button.search"}`                 | Click an actionable element.                                                                                |
| `{"hover":"#filters"}`                      | Move the pointer over the element.                                                                          |
| `{"select":"#color","value":"blue"}`        | Select a native option by its exact value, up to 1,024 characters.                                          |
| `{"check":"#stock","checked":false}`        | Set a checkbox to the requested state. Repeating the action leaves it in that state.                        |
| `{"press":"#query","key":"Enter"}`          | Focus the element and press `Enter`, `Escape`, `Tab`, `ArrowUp`, `ArrowDown`, `ArrowLeft`, or `ArrowRight`. |
| `{"scroll":3}`                              | Scroll down 600 pixels per step at 100 ms intervals, up to 50 steps.                                        |
| `{"navigate":"https://example.com/recent"}` | Load an absolute same-origin URL in the current tab.                                                        |
| `{"reload":true}`                           | Reload the current tab. Both navigation actions wait for DOMContentLoaded.                                  |
| `{"load":"load"}`                           | Wait for `load`, `domcontentloaded`, or `networkidle`.                                                      |
| `{"waitMs":100}`                            | Pause for 1 to 5,000 ms.                                                                                    |

### Wait for an update

A `wait` checks the first CSS match. Choose one condition per wait.

- `{"wait":"h1"}` waits for visibility. Set `state` to `visible`, `attached`, `hidden`, `detached`, `enabled`, `disabled`, `checked`, or `unchecked`. A missing element satisfies `hidden` and `detached`.
- `{"wait":"h1","text":"In stock"}` waits for a case-sensitive substring of the element's DOM text content. Use 1 to 1,024 characters.
- `{"wait":"#list","attr":"aria-busy","value":"false"}` waits for an exact attribute value of up to 1,024 characters. An empty string matches an empty attribute. A missing attribute doesn't match.

Text and attribute checks include hidden elements. Add `timeoutMs` from 1 to 30,000 to bound a wait. The plan or session deadline still applies. A timeout fails the plan or closes the live session.

### Read selected values

Each `extract` action appends an object to `extractions` in action order. Each object includes the URL at extraction time, an array of `values`, and a `truncated` flag. Use `{"extract":"li"}` for DOM text content, including hidden descendants, or `{"extract":"a","attr":"href"}` for literal attribute values. Missing attributes return `null`. An empty selection returns `[]`. Wait for the list to settle first because Spider reads matches in order and the page can change between reads.

Set `limit` from 1 to 100 (default 100). If more elements match, `truncated` is true. Each extraction allows up to 256 KiB of JSON-encoded values. Set `"includeHtml":false` on the page to skip the full DOM. Omit `htmlPath` in that case. Screenshot and network settings still apply.

## Read the results

Success writes a JSON object with a `pages` array to stdout. Each entry includes the final `url`, HTTP `status`, `blocked` request count, `scriptErrors` count and `network` array. Check both counts when reviewing a capture. By default, the `html` field contains the serialized DOM unless the plan sets `htmlPath`, which returns that path and writes the DOM as UTF-8. Set `screenshotPath` for a PNG of the visible viewport. A failure returns a nonzero exit code with a short diagnostic on stderr. A file creation error may leave earlier outputs on disk.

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

| Operation                                            | Arguments and effect                                                                                                                          |
| ---------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------- |
| `open`                                               | Start an isolated browser with an absolute `url` on the configured origin.                                                                    |
| `navigate`, `reload`                                 | Supply a new same-origin `url` for `navigate`. Use `reload` with no arguments to refresh the current page. Both keep the tab.                 |
| `wait`                                               | Pass a CSS `selector` and an optional [wait condition](#wait-for-an-update) and `timeoutMs`.                                                  |
| `fill`, `click`, `hover`, `select`, `check`, `press` | Pass a CSS `selector` and the same arguments as the [control actions](#interact-with-controls). Use `fill` for the plan's `type` action.      |
| `scroll`                                             | Pass `steps` from 1 to 50 to scroll down 600 pixels per step.                                                                                 |
| `extract`                                            | Pass a CSS `selector` and optional `attr` and `limit`. Returns [selected values](#read-selected-values) in `values` and the `truncated` flag. |
| `capture`                                            | Return the current DOM and cumulative `network` history. Set `"screenshot":true` to include a base64 viewport PNG in `png`.                   |
| `status`                                             | Check the remaining command count in `remaining` and the time left in `expiresInMs`. This command counts toward the limit.                    |
| `close`                                              | End the session and save state if you configured `--state-out`. Pass `"save":false` to discard unsaved changes.                               |

To read the heading twice in the same tab, start a session and send these commands. The two `extract` replies should each contain `"values":["In stock"]`.

```jsonl
{"op":"open","url":"http://127.0.0.1:8765/live.html"}
{"op":"wait","selector":"h1","text":"In stock","timeoutMs":5000}
{"op":"extract","selector":"h1"}
{"op":"reload"}
{"op":"wait","selector":"h1","text":"In stock","timeoutMs":5000}
{"op":"extract","selector":"h1"}
{"op":"status"}
{"op":"close","save":false}
```

After `close`, use `open` to start with a fresh tab, browser context, network history, and session ID. If configured, Spider loads `--state-in` again. With `--state-out`, restart the process for another session, even if you discarded the first one.

Set the network policy at startup. Use `--block media,image` for a comma-separated list of [resource types](#read-the-results). Sessions block media by default and record response metadata across navigations. Use `--capture off` to disable recording or `--capture text` to include eligible API bodies.

To resume [private state](#reuse-a-private-session), pass `--state-in /private/shop.json`. To save it on explicit close, add `--state-out /private/shop-next.json`. Replace these paths with private local paths. An error, timeout, or end of input before close discards unsaved state. On failure, the CLI exits with a nonzero status and leaves earlier replies on stdout.

Each process supports one active session and up to 10 open attempts, or one attempt with `--state-out`. A session lasts up to five minutes, including idle time. Set `--session-ms` to a shorter lifetime in milliseconds. Allow up to 30 seconds per command plus cleanup. The session accepts 64 commands including open, plus close. Each command fits in 32 KiB. The [browser limits](#read-the-results) apply across the session, with 12 document requests in total, up to 2 MiB each for the DOM and PNG, and 8 MiB of JSON per reply.

## Reuse a private session

Each invocation starts fresh by default. To name a session, add `"session": {"savePath": "shop.json"}` to the top level of a plan. On a later run, set `"session": {"loadPath": "shop.json", "savePath": "shop-next.json"}`. Either path is optional. The snapshot holds exact-host, unpartitioned cookies and local storage for the plan's origin. Other browser data, including IndexedDB and session storage, is excluded.

Treat snapshots as credentials. Use a private directory outside the repository. On Linux the loader requires an owner-only regular file owned by the current user, with one hard link and no final symlink. It rejects other origins and files over 1 MiB. Outputs are created exclusively with owner-only permissions. Existing files are never overwritten. Reports omit cookie headers, but page content, screenshots, query strings and API bodies can contain secrets.

## Network boundaries

Spider reads `/robots.txt` without cookies and applies `BloodSpider` rules, including crawl delay, before requesting pages and assets. A 404 or 410 means there are no rules. Other unsuccessful robots checks stop the plan. The sandboxed Chromium context stays offline. Node issues only same-origin GET requests and checks each redirect destination. Service workers, WebSockets, downloads and subframes are disabled. Only run trusted plans and URLs. GET requests can still change application state. Local and private addresses are usable, and URL checks cannot prevent DNS changes. Use network isolation for sensitive environments.

Chromium reports offline network status because Spider supplies each allowed response separately. Applications that require online status, streaming, frames, POST, or third-party assets may render incompletely.

Run `python3 scripts/browser.py ./spider` or `python3 scripts/browser.py --adapter-only` to check real redirects, scripts, API calls, sessions, output files and blocked requests against two loopback servers.
