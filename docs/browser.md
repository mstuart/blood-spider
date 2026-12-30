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

By default, `wait` checks the first CSS match. Choose one condition per wait.

- `{"wait":"h1"}` waits for visibility. Set `state` to `visible`, `attached`, `hidden`, `detached`, `enabled`, `disabled`, `checked`, or `unchecked`. A missing element satisfies `hidden` and `detached`.
- `{"wait":"h1","text":"In stock"}` waits for a case-sensitive substring of the element's DOM text content. Use 1 to 1,024 characters.
- `{"wait":"#list","attr":"aria-busy","value":"false"}` waits for an exact attribute value of up to 1,024 characters. An empty string matches an empty attribute. A missing attribute doesn't match.

Text and attribute checks include hidden elements. Add `timeoutMs` from 1 to 30,000 to bound a wait. The plan or session deadline still applies. A timeout fails the plan or closes the live session.

To wait for a list, use `{"wait":"#results li","minCount":3,"stableMs":200,"timeoutMs":5000}`. Spider waits for at least 3 matches and checks that their text content, in order, stays the same across samples for 200 ms. Changes outside the selection don't restart the clock. This can catch a list that replaces its rows without changing its length.

Use `minCount` (1 to 1,000), `stableMs` (1 to 5,000 ms), or both. A count alone returns as soon as enough elements match. A stability check alone requires at least one match. These list checks include hidden elements and replace the single-element conditions above. Set `timeoutMs` longer than `stableMs`. Spider samples roughly every 50 ms and can miss brief changes. For pages with an explicit completion marker, prefer a wait on that marker.

### Read selected values

Each `extract` action appends an object to `extractions` in action order. Each object includes the URL at extraction time, an array of `values`, and a `truncated` flag. Use `{"extract":"li"}` for DOM text content, including hidden descendants, or `{"extract":"a","attr":"href"}` for literal attribute values. Missing attributes return `null`. An empty selection returns `[]`. Wait for the list to settle first because Spider reads matches in order and the page can change between reads.

Set `limit` from 1 to 100 (default 100). If more elements match, `truncated` is true. Each extraction allows up to 256 KiB of JSON-encoded values. Set `"includeHtml":false` on the page to skip the full DOM. Omit `htmlPath` in that case. Screenshot and network settings still apply.

## Collect a changing list

Use `collect` when a page loads more items in place. By default, Spider keeps distinct values across updates, even when the page discards earlier rows. To distinguish items with the same value, [collect rows by key](#collect-rows-by-key). Choose a control that only loads more results. Spider can click it repeatedly.

With the [local server](#try-it-locally) running, run the [field notes plan](../examples/browser-collection.json) from the repository root. Use a fresh output path if `observations.html` already exists.

```sh
./spider browser examples/browser-collection.json
./spider discover observations.html
./spider article observations.html --text
```

The plan waits for 2 links, then clicks **Load more sightings** twice. Its `pages[0].collections[0]` contains the following result.

```json
{
  "url": "http://127.0.0.1:8765/browser-collection.html",
  "values": ["/birds/swallow", "/birds/heron", "/birds/osprey", "/birds/egret"],
  "rounds": 2,
  "stopReason": "control-missing"
}
```

The page lists the heron twice. The collection reports it once. The plan uses [`"includeShadow":"flatten"`](#read-open-shadow-roots) to save the story and sightings from two web components as ordinary HTML. The saved file contains the final DOM, including duplicates.

Expect `discover` to find 5 listings and [`article`](articles.md) to print 2 paragraphs, ending with the sighting of an egret. Both commands read the file locally. If the page recycles rows, use `values` to recover items that have left the DOM.

### Collect rows by key

Use `keyAttr` and `fields` together when several products share a price. The [example page](../examples/browser-rows.html) reuses two list elements for four products. Start the [local server](#try-it-locally), then run the [plan](../examples/browser-rows.json) from the repository root.

```sh
./spider browser examples/browser-rows.json
```

This action reads each product's ID, name, link, and price.

```json
{
  "collect": "li",
  "keyAttr": "data-id",
  "fields": {
    "name": { "selector": "a" },
    "href": { "selector": "a", "attr": "href" },
    "price": { "selector": ".price" }
  },
  "scroll": true,
  "timeoutMs": 1200
}
```

The first three products cost `$10`. Collecting only `.price` stops after one scroll because the price hasn't changed. With `keyAttr`, each new product ID counts as progress. Look for keys `101`, `102`, `103`, and `104` in `pages[0].collections[0].rows`, in that order.

On the third scroll, the price for `103` changes to `$12`. Spider keeps the first stable observation in `rows` and marks it for review.

```json
{
  "key": "103",
  "fields": { "name": "Paper", "href": "/items/103", "price": "$10" },
  "conflicted": true
}
```

Check `conflicts` for the same key before using its fields. Each distinct alternative appears once with its `key` and `fields`. In this example, `conflicts[0].fields.price` is `"$12"`. The update doesn't introduce a new key, so Spider stops after three scrolls with `"stopReason": "no-new-keys"`.

When you adapt the action to another list, follow these rules.

- Set `collect` to the row selector and `keyAttr` to an attribute on that row. Spider compares literal strings. A missing or blank key in a stable sample fails the action. Exclude loading placeholders from the selector.
- Define 1 to 16 named fields. Start each name with an ASCII letter and use up to 64 letters, digits, or underscores in total. The names `constructor` and `prototype` are reserved.
- Use `{}` for row text or `{"attr":"title"}` for a literal row attribute. Add `selector` to read the first matching descendant with the row's native CSS `querySelector`. This lookup stays within the row's DOM tree and can't cross a shadow boundary. A missing descendant or attribute returns `null`. Empty strings stay empty. Omit the action's top-level `attr`.
- Spider reads each key and all its fields in one browser task per sample. Stability covers the ordered keys and all field values. The `limit` counts distinct keys. The action fails above 100 distinct alternatives across all keys or if the JSON for `rows` and `conflicts` together exceeds 256 KiB.

### Choose how to load more

Supply exactly one of `loadMore` or `scroll` in each action.

```json
{
  "collect": "#sightings a",
  "attr": "href",
  "loadMore": "#more",
  "maxRounds": 4
}
```

Use `loadMore` for a CSS selector matching one control. For a feed that loads at the bottom of the document, use `scroll` instead.

```json
{
  "collect": ".entry",
  "scroll": true,
  "limit": 50,
  "stableMs": 250,
  "timeoutMs": 2000
}
```

Spider samples all matches together before the first click or scroll and after each one. Without `keyAttr`, it compares ordered DOM text content, including hidden descendants, or literal attribute values when you specify `attr`. It skips missing attributes and keeps the first occurrence of each exact string, including empty strings. Use a stable identifier such as `data-id` to distinguish items that share a label.

| Option      | Default | Effect                                                                                               |
| ----------- | ------- | ---------------------------------------------------------------------------------------------------- |
| `limit`     | 100     | Set the maximum number of distinct values or keys, from 1 to 100.                                    |
| `maxRounds` | 5       | Allow 1 to 20 clicks or scrolls after the initial sample.                                            |
| `stableMs`  | 200     | Require the selected values to stay unchanged for 1 to 5,000 ms.                                     |
| `timeoutMs` | 3,000   | Allow up to 30,000 ms per sampling window. Set it longer than `stableMs`. It also bounds each click. |

Spider gives each update the full sampling window to produce a new value or key. It also waits for a missing, hidden, or disabled control to become available again within that window. The plan or session deadline still applies across all rounds.

Each list wait or collection sample allows up to 1,000 matches and 256 KiB of JSON-encoded values. Each collection also limits all returned values together to 256 KiB. The operation fails if the page navigates during collection, multiple controls match, the selected values never settle, or a sample exceeds either limit.

### Check why collection stopped

Each `collect` appends one entry to `collections` in action order. `rounds` counts clicks or scrolls, including the last one if it returned nothing new.

| `stopReason`                                            | What to check                                                                                                      |
| ------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------ |
| `control-missing`, `control-hidden`, `control-disabled` | The control disappeared, became hidden, or was disabled. Check its selector and whether the app was still loading. |
| `empty`                                                 | The initial window yielded no values. Check the selector, attribute, and blocked requests.                         |
| `no-new-values`                                         | A full window passed without a new stable value. Check for duplicates or increase `timeoutMs` for slow requests.   |
| `no-new-keys`                                           | A full window passed without a new stable key. Check `conflicts` for changes to known keys.                        |
| `limit`, `max-rounds`                                   | The value, key, or interaction limit was reached. More items may remain.                                           |

A stop reason doesn't establish that the list is complete. Scrolling moves directly to the document bottom and can skip rows in virtualized lists. Use a more specific selector if a loading placeholder appears in `values`.

### Read open shadow roots

CSS selectors in plans and sessions can reach elements inside open shadow roots. For example, use `{"extract":"product-card .price"}` to read prices inside those components. By default, the HTML capture omits shadow roots. To include them, leave HTML capture enabled and set `includeShadow` on the page or session `capture` command.

- Use `"includeShadow":"flatten"` for native extraction. Spider keeps each host element and replaces its children with the open shadow tree. It fills slots with their assigned nodes or fallback content, including nested slots. Unassigned children drop out. Flattening stops with an error above 100,000 visited nodes or 128 levels of nesting.
- Use `"includeShadow":true` to preserve component boundaries in declarative `<template shadowrootmode="open">` elements. This requires Chromium with `Element.getHTML()` support. Native readers can skip template contents.

Closed roots remain inaccessible. Flattening copies markup, including hidden content and existing form attributes. It doesn't copy typed values into attributes, but the application may already have written them to the page. Treat captures as private, untrusted HTML.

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

| Operation                                            | Arguments and effect                                                                                                                                                              |
| ---------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `open`                                               | Start an isolated browser with an absolute `url` on the configured origin.                                                                                                        |
| `navigate`, `reload`                                 | Supply a new same-origin `url` for `navigate`. Use `reload` with no arguments to refresh the current page. Both keep the tab.                                                     |
| `wait`                                               | Pass a CSS `selector` and an optional [wait condition](#wait-for-an-update) and `timeoutMs`.                                                                                      |
| `fill`, `click`, `hover`, `select`, `check`, `press` | Pass a CSS `selector` and the same arguments as the [control actions](#interact-with-controls). Use `fill` for the plan's `type` action.                                          |
| `scroll`                                             | Pass `steps` from 1 to 50 to scroll down 600 pixels per step.                                                                                                                     |
| `extract`                                            | Pass a CSS `selector` and optional `attr` and `limit`. Returns [selected values](#read-selected-values) in `values` and the `truncated` flag.                                     |
| `collect`                                            | Pass `selector` and [collection options](#choose-how-to-load-more). Returns `rounds`, `stopReason`, and either `values` or [`rows` and `conflicts`](#collect-rows-by-key).        |
| `capture`                                            | Return the current DOM and cumulative `network` history. Use [`includeShadow`](#read-open-shadow-roots) for open roots or `"screenshot":true` for a base64 viewport PNG in `png`. |
| `status`                                             | Check the remaining command count in `remaining` and the time left in `expiresInMs`. This command counts toward the limit.                                                        |
| `close`                                              | End the session and save state if you configured `--state-out`. Pass `"save":false` to discard unsaved changes.                                                                   |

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

Run `python3 scripts/browser.py ./spider` or `python3 scripts/browser.py --adapter-only` to check redirects, scripts, API calls, sessions, dynamic lists, shadow roots, output files, and blocked requests against two loopback servers. The binary test also runs `discover` and `article` on the saved field notes.
