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

## Locate a failed action

The CLI reports the failing stage on stderr. For example, `page 2 action 3 failed (collect timeout)` points to the third action on the second page. Both indices start at one. The CLI keeps browser logs private and reports a generic failure for unexpected renderer messages.

For a `collect timeout`, check that required fields and page markers match the rows and that the list stays stable for `stableMs`. For a `wait timeout`, check the selector and condition. For a `waitApi timeout`, check the request filters and projected fields. The plan's `timeoutMs` still limits the whole run. If that deadline expires first, Spider reports `plan deadline exceeded`.

## Choose HTTP or Chromium

For a mix of static pages and applications, use the native CLI to check the HTML. With the [local server](#try-it-locally) running and a build in the repository root, try the [automatic plan](../examples/browser-auto.json).

```sh
./spider browser examples/browser-auto.json
```

If you installed the CLI separately, set `SPIDER_BIN` to its trusted absolute path. For example, with `spider` on your PATH, run these commands from the matching source tree.

```sh
export SPIDER_BIN="$(command -v spider)"
spider browser examples/browser-auto.json
```

To work from another directory, launch Node directly with absolute paths to `renderer/browser.mjs` and the plan file. The adapter and [browser pool](#reuse-chromium-across-plans) use `SPIDER_BIN` for validation. Without it they use the executable in the source tree. If a plan needs validation and the configured executable is unavailable, Spider stops before requesting the site.

The first page returns `["Field Notes"]` without launching Chromium. The second page initially says `Checking stock`. It fails the text check, so Spider opens that page in Chromium, waits for the update, and validates the result again. Look for `["In stock"]` under `pages[1].validation.values` and a single fallback under `metrics.fallbacks`.

```json
{
  "strategy": "auto",
  "rules": [{ "pathPrefix": "/dashboard/", "strategy": "browser" }],
  "pages": [
    {
      "url": "http://127.0.0.1:8765/live.html",
      "validate": { "css": "h1", "contains": "In stock" },
      "fallbackActions": [{ "wait": "h1", "text": "In stock" }],
      "includeHtml": false
    }
  ]
}
```

Each plan uses one of three strategies. Up to 32 explicit `rules` override the plan default. The first prefix that matches the original URL's normalized, encoded pathname wins. Prefixes start with `/`, ignore the query string and match literally. Use a trailing slash to match a directory.

- `browser` is the default. Run `actions` on the live page. An optional `validate` check applies to the final captured markup.
- `http` requires `validate`. Make an anonymous GET, follow up to five same-origin redirects and return the original HTML if validation passes. A failed check stops the plan.
- `auto` tries `http` first. Only a successful document that falls short of the required matches triggers a browser GET of the original URL. Spider runs any `fallbackActions` after DOMContentLoaded and validates the resulting markup. Use a wait for asynchronous content. The server may receive two GETs. Robots denial, HTTP errors, invalid input, extraction errors and budget failures stop the plan without a retry.

For HTTP and auto pages, omit `actions`, screenshots and shadow capture. Keep any browser session files in a separate browser-only plan. Probes send no cookies and discard Set-Cookie headers. Browser tabs still share one fresh context within a plan. Probes require UTF-8 `text/html` up to 2 MiB. The plan's request, response and time budgets cover both attempts together.

The validation step runs `spider batch css` with captured HTML on stdin. Supply a native `css` selector and optional `minCount` (1–1,000, default 1), `minLength` (1–65,536 trimmed UTF-16 units, default 1), and case-sensitive `contains` (up to 1,024 characters). Each qualifying value must meet both text conditions. `validation.values` contains all selected strings, including those below the threshold. `matched` counts qualifying values. A failing final validation produces no report or new output files. Each check accepts up to 1,000 values, 4 MiB of JSON input and 256 KiB of native output.

### Measure cost

Explicit strategies, rules and pooled jobs include metrics. Set `"metrics":true` to request them for an ordinary plan. Each page reports its resolved `strategy`, final `engine`, `httpMs` and `browserMs`. A probe adds `httpMatched`. A retry adds `"fallback":"validation"`. The plan reports `elapsedMs`, `httpPages` and `browserPages` by final engine, `fallbacks`, Chromium `launches`, and whether a running process was `reused`. The `requests` and decoded `bytes` counters include probes, browser requests and assets. They exclude blocked requests and robots traffic. `robotsChecks` counts distinct origins checked. Times include native validation and any launch, up through closing the context. They exclude writing outputs and shutting down the process.

## Reuse Chromium across plans

Run a local pool with one or more explicitly approved origins. Feed **trusted** plans as newline-terminated JSON, one complete plan per line. The example sends the automatic plan twice.

```sh
node -e 'const plan = require("./examples/browser-auto.json"); for (let i = 0; i < 2; i++) console.log(JSON.stringify(plan))' |
  node renderer/browser-pool.mjs --browser-origin http://127.0.0.1:8765
```

Each reply includes a one-based input line `id`, `ok`, and either the plan report or a short `error`. Check each reply. A bad plan leaves the worker ready for another line. Oversized or unterminated lines stop the worker. Close stdin to drain jobs and shut down. Each process is retired after 50 browser plans or on a job failure. Every job gets a new context, cookie jar, storage and network history. Pool jobs cannot read or write session files, screenshots or HTML files.

Use `--workers 2` to run independent sites concurrently (1–4, default 1). Repeat `--browser-origin` for each authorized origin, including asset origins, up to 64. Plans sharing any origin wait for one another. Replies can arrive out of order. Run a separate pool per trust boundary. A browser context does not provide operating system isolation.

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
| `{"select":"#color","label":"Blue ink"}`    | Choose the first option with this exact label, up to 1,024 characters.                                      |
| `{"select":"#row","index":1}`               | Choose the second option. Positions start at 0 and count options across groups.                             |
| `{"check":"#stock","checked":false}`        | Set a checkbox to the requested state. Repeating the action leaves it in that state.                        |
| `{"press":"#query","key":"Enter"}`          | Focus the element and press `Enter`, `Escape`, `Tab`, `ArrowUp`, `ArrowDown`, `ArrowLeft`, or `ArrowRight`. |
| `{"scroll":3}`                              | Scroll down 600 pixels per step at 100 ms intervals, up to 50 steps.                                        |
| `{"navigate":"https://example.com/recent"}` | Load an absolute same-origin URL in the current tab.                                                        |
| `{"reload":true}`                           | Reload the current tab. Both navigation actions wait for DOMContentLoaded.                                  |
| `{"load":"load"}`                           | Wait for `load`, `domcontentloaded`, or `networkidle`.                                                      |
| `{"waitMs":100}`                            | Pause for 1 to 5,000 ms.                                                                                    |

### Select by label or position

If a site generates new option values on every visit, use `label` to match the name shown in the menu. For `<option value="19" label="Foil">Silver</option>`, choose `{"select":"#row","label":"Foil"}`. When the option has no `label` attribute, the browser uses its text. Matching is case-sensitive.

Use `index` when labels repeat and the order is predictable. Count placeholders and disabled options too. If the site reorders options as it loads, [wait for the list to settle](#wait-for-an-update) before selecting by position. In a [live session](#keep-a-page-open), send `{"op":"select","selector":"#row","index":1}`.

### Select several options

For a native `<select multiple>`, pass `values`, `labels`, or `indices` to replace the entire selection at once. Separate actions leave only the last choice selected. This example picks two topics, reads the selected values in document order and clears the control.

```json
[
  { "select": "#topics", "labels": ["Music", "Art"] },
  { "extract": "#topics option:checked", "attr": "value" },
  { "select": "#topics", "values": [] }
]
```

Use one selection argument per action. Each array accepts up to 16 distinct entries. Use strings of at most 1,024 characters for values or labels and nonnegative integers for positions. An empty array clears the selection.

Spider waits for a visible, enabled control and the first option matching each choice to be present and enabled. It then updates the selection and fires one `input` event followed by one `change` event. If a choice never arrives, the action times out without applying a partial selection.

Use `:checked` for the current selection. The `selected` attribute describes the initial state. If options lack explicit `value` attributes, omit `attr` to read their text. In a [live session](#keep-a-page-open), send `{"op":"select","selector":"#topics","values":["music","art"]}`.

### Wait for an update

By default, `wait` checks the first CSS match. Choose one condition per wait.

- `{"wait":"h1"}` waits for visibility. Set `state` to `visible`, `attached`, `hidden`, `detached`, `enabled`, `disabled`, `checked`, or `unchecked`. A missing element satisfies `hidden` and `detached`.
- `{"wait":"h1","text":"In stock"}` waits for a case-sensitive substring of the element's DOM text content. Use 1 to 1,024 characters.
- `{"wait":"#list","attr":"aria-busy","value":"false"}` waits for an exact attribute value of up to 1,024 characters. An empty string matches an empty attribute. A missing attribute doesn't match.

Text and attribute checks include hidden elements. Add `timeoutMs` from 1 to 30,000 to bound a wait. The plan or session deadline still applies. A timeout fails the plan or closes the live session.

To wait for a list, use `{"wait":"#results li","minCount":3,"stableMs":200,"timeoutMs":5000}`. Spider waits for at least 3 matches and checks that their text content, in order, stays the same across samples for 200 ms. Changes outside the selection don't restart the clock. This can catch a list that replaces its rows without changing its length.

If the page reloads during a list wait, the new document needs its own full `stableMs` interval. This applies even if the URL and the first row still say the same thing. A history change inside the current document keeps the timer running. The original `timeoutMs` covers both documents. If the page shows a stable “Loading” row, wait for a completion marker or select only rows with data.

Use `minCount` (1 to 1,000), `stableMs` (1 to 5,000 ms), or both. A count alone succeeds when the browser reports enough elements by the deadline. If a busy page returns the count late, the wait times out even when the list is full. An in-progress browser call can take longer than the timeout to return. A stability check alone requires at least one match. These list checks include hidden elements and replace the single-element conditions above. Set `timeoutMs` longer than `stableMs`. Spider samples roughly every 50 ms and can miss brief changes. For pages with an explicit completion marker, prefer a wait on that marker.

### Read selected values

Each `extract` action appends an object to `extractions` in action order. Each object includes the URL at extraction time, an array of `values`, and a `truncated` flag. Use `{"extract":"li"}` for DOM text content, including hidden descendants, or `{"extract":"a","attr":"href"}` for literal attribute values. Missing attributes return `null`. An empty selection returns `[]`.

Spider reads all selected values in one browser task, so a page that refreshes every few milliseconds can still yield one consistent list. Two separate actions can see different updates. Use a [list wait](#wait-for-an-update) first when you need settled results, or [collect rows by key](#collect-rows-by-key) to read several fields together.

Set `limit` from 1 to 100 (default 100). If more elements match, `truncated` is true. Each extraction allows up to 256 KiB of JSON-encoded values. Spider reads only the requested prefix even if more than 1,000 elements match. Set `"includeHtml":false` on the page to skip the full DOM. Omit `htmlPath` in that case. Screenshot and network settings still apply.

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
    "price": {
      "selector": ".price",
      "required": true,
      "matchKeyAttr": "data-item"
    }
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
- Use `{}` for row text or `{"attr":"title"}` for a literal row attribute. Add `selector` to read the first matching descendant with the row's native CSS `querySelector`. Set `"shadow":true` on a field with a selector to [search open shadow roots](#read-open-shadow-roots) within that row. A missing descendant or attribute returns `null`. Empty strings stay empty. Omit the action's top-level `attr`.
- Spider reads each key and all its fields in one browser task per sample. Stability covers the ordered keys and all field values. The `limit` counts distinct keys. The action fails above 100 distinct alternatives across all keys or if the JSON for `rows` and `conflicts` together exceeds 256 KiB.

### Require a single price per row

If a product has both a list price and a sale price, selecting the first price can return the wrong one. Select the current price and mark it as required.

```json
{
  "collect": "article[data-id]",
  "keyAttr": "data-id",
  "fields": {
    "price": { "selector": ".current", "required": true },
    "currency": { "attr": "data-currency", "required": true }
  },
  "loadMore": "#more",
  "stableMs": 200,
  "timeoutMs": 3000
}
```

Each required field needs exactly one match per selected row and a nonblank value. Without a selector the match is the row itself. With `"shadow":true` Spider counts matches across the row and all its open shadow roots. Hidden matches count. A temporary duplicate, missing attribute or blank value restarts the stability check for the whole sample. If the problem persists, the action fails at the round deadline. Spider never clicks or scrolls past that sample.

This setting checks the rows present. It cannot guarantee that the list contains any rows. Use a [list wait](#wait-for-an-update) first if the page must have a result.

### Match a label to its row

A virtual list can reuse a row for product `104` while the price still belongs to product `103`. A single nonblank price can pass `required` and remain unchanged for the entire `stableMs` interval.

If the price carries its own product ID, compare it with the row key. The [example plan](../examples/browser-rows.json) sets `keyAttr` to `data-id` and `matchKeyAttr` to `data-item` on the price field. In the following row, Spider waits for `data-item="104"` on the price before accepting the sample.

```html
<li data-id="104"><span class="price" data-item="103">$10</span></li>
```

In a plan or [live session](#keep-a-page-open), set `matchKeyAttr` on a field with a `selector` and `"required": true`. Spider checks the attribute on the same descendant it reads for text or `attr`. The strings must match exactly, including case and whitespace. A missing or different ID restarts the stability check for the whole sample. Spider records no rows or conflicts from that sample. If the mismatch persists until `timeoutMs`, the action fails without advancing the list.

Choose a marker that updates with the field's value. If the application changes both IDs before updating the price, use a completion marker on the panel instead.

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

By default, `scroll: true` jumps to the bottom of the document. If the application replaces rows as you move through a long list, set `scrollBy` to a positive step of 1 to 4,096 CSS pixels. For a list inside a scrolling panel, use `scrollContainer` to select the panel. For example, this action reads a product list in 180-pixel steps.

```json
{
  "collect": "#products [data-id]",
  "keyAttr": "data-id",
  "fields": { "name": { "selector": ".name" } },
  "scroll": true,
  "scrollContainer": "#products",
  "scrollBy": 180,
  "maxRounds": 12
}
```

Choose a step smaller than the height of the visible list so consecutive samples overlap. With `scrollBy`, Spider can cross a window containing only known rows. It waits the full `timeoutMs` for updates, then checks the scroll position and remaining space again. If the last step moved down and the viewport is still below its starting point, Spider can continue into space added during the wait. It stops if the list has shrunk to fit the viewport. Each step counts toward `maxRounds`. Allow time for duplicate windows in the plan or session deadline.

Use both options only with `scroll: true`. You can omit either option. A container selector must match one element with a positive client height when Spider scrolls it. During stepped collection, Spider refuses to scroll a replacement panel even if it matches the same selector. Without a step, Spider scrolls directly to the bottom of the panel. The row selector still applies to the whole document or the selected frame. Include the panel in the row selector to exclude unrelated rows.

If a list assigns new keys before their labels or prices arrive, [match a label to its row](#match-a-label-to-its-row) on every scroll. When the application marks the panel busy on every refresh, use a selector such as `#products[aria-busy="false"] [data-id]` to sample only completed updates. A separate wait before collection covers only the first window. Without a completion marker, choose `stableMs` longer than the expected delay between field updates and inspect the results for stale pairs.

Spider samples all matches together before the first click or scroll and after each one. Without `keyAttr`, it compares ordered DOM text content, including hidden descendants, or literal attribute values when you specify `attr`. It skips missing attributes and keeps the first occurrence of each exact string, including empty strings. Use a stable identifier such as `data-id` to distinguish items that share a label.

| Option      | Default | Effect                                                                                               |
| ----------- | ------- | ---------------------------------------------------------------------------------------------------- |
| `limit`     | 100     | Set the maximum number of distinct values or keys, from 1 to 100.                                    |
| `maxRounds` | 5       | Allow 1 to 20 clicks or scrolls after the initial sample.                                            |
| `stableMs`  | 200     | Require the selected values to stay unchanged for 1 to 5,000 ms.                                     |
| `timeoutMs` | 3,000   | Allow up to 30,000 ms per sampling window. Set it longer than `stableMs`. It also bounds each click. |

Spider gives each update the full sampling window to produce a new value or key. It also waits for a missing, hidden, or disabled control to become available again within that window. Spider keeps stable observations made during this wait, even if the page replaces them before the next click. If the pre-click check detects a change, the list must stay stable again for `stableMs` within the same window. Exclude placeholder text from the selector when possible. The plan or session deadline still applies across all rounds.

Each list wait or collection sample allows up to 1,000 matches and 256 KiB of JSON-encoded values. Each collection also limits all returned values together to 256 KiB. The operation fails if multiple controls match, the selected values never settle or a sample exceeds either limit. By default, navigation during collection also fails the action.

### Continue past a page of duplicates

A pager can advance from page 1 to page 2 without adding a distinct item. Use `pageMarker` with `loadMore` to track the current page. This example reads a literal `data-page` value from a single status element.

```json
{
  "collect": "#products a",
  "attr": "href",
  "loadMore": "#next",
  "pageMarker": "[aria-current=page]",
  "pageAttr": "data-page",
  "maxRounds": 6
}
```

A change from `1` to `2` lets Spider continue even if page 2 repeats the products on page 1. The collection still returns each distinct link once. Keep `maxRounds` and `limit` low enough for the site.

Omit `pageAttr` to use the element's text. The selector must match exactly one element in the selected document or frame, outside shadow roots. Choose a nonblank value of at most 1,024 UTF-16 code units that changes once per page. A missing, ambiguous or repeated marker that persists through the sampling window fails the action.

If the pager updates before the rows, Spider can click past a page while its products are still loading. When each link carries its own page ID, add `"rowPageAttr": "data-from"` to the example. On page 2, Spider waits for at least one link and checks that every selected link has `data-from="2"`, including links beyond `limit`.

Use `rowPageAttr` with `pageMarker` in a plan or [live session](#keep-a-page-open), with or without `keyAttr`. Spider compares each row's attribute with the page ID exactly, including case and whitespace. A missing or different ID restarts the stability check for the whole sample. An empty list does too, unless the pager [explicitly reports zero rows](#wait-for-all-rows-on-each-page). Spider records no values, rows, or conflicts from that sample. If the rows never match, the action fails at the round deadline without clicking again.

Choose an attribute that changes with the row content. If the site updates all IDs before the content, use a page marker that signals the completed update.

With a marker, same-document history changes are allowed. The result includes the final URL. A reload or replacement document still fails. For a link that loads a new document, [follow the destination in a crawl](filters.md#follow-a-custom-attribute).

### Wait for all rows on each page

Some lists render a few rows at a time. The first row can have the right page ID and stay unchanged for `stableMs` while other rows are still loading. If the pager reports how many rows to expect on the current page, read that attribute with `rowCountAttr`.

```json
{
  "collect": "#products a",
  "attr": "href",
  "loadMore": "#next",
  "pageMarker": "[aria-current=page]",
  "pageAttr": "data-page",
  "rowPageAttr": "data-from",
  "rowCountAttr": "data-count"
}
```

For a marker with `data-page="2" data-count="12"`, Spider waits for exactly 12 matching links, each with `data-from="2"`, before starting the stability check. It counts all matches, including hidden rows and duplicates, before applying `limit`. Use the expected count for this page. A running count of rendered items or a total across all pages can give incorrect results.

Use `rowCountAttr` with `pageMarker` in a plan or live session. You can omit `rowPageAttr` if rows lack page IDs. The count must match the decimal number of rows from 0 to 1,000 exactly, without spaces, leading zeros, or separators. If the count stays missing, invalid, or different through `timeoutMs`, collection fails without saving the partial sample or clicking again.

An explicit `0` with no matching rows permits an empty page even with `rowPageAttr`. If it stays empty for the full window, Spider stops without another click.

### Check why collection stopped

Each `collect` appends one entry to `collections` in action order. `rounds` counts clicks or scrolls, including the last one if it returned nothing new.

| `stopReason`                                            | What to check                                                                                                      |
| ------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------ |
| `control-missing`, `control-hidden`, `control-disabled` | The control disappeared, became hidden, or was disabled. Check its selector and whether the app was still loading. |
| `empty`                                                 | The initial window yielded no values. Check the selector, attribute, and blocked requests.                         |
| `no-new-values`                                         | A full window passed without a new stable value. Check for duplicates or increase `timeoutMs` for slow requests.   |
| `no-new-keys`                                           | A full window passed without a new stable key. Check `conflicts` for changes to known keys.                        |
| `limit`, `max-rounds`                                   | The value, key, or interaction limit was reached. More items may remain.                                           |

A stop reason doesn't establish that the list is complete. A large scroll step can skip rows in virtualized lists. Use a more specific selector if a loading placeholder appears in `values`.

### Read open shadow roots

CSS selectors in plans and sessions can reach elements inside open shadow roots. For example, use `{"extract":"product-card .price"}` to read prices inside those components.

To keep each price with its product ID as cards change, enable shadow lookup on individual fields.

```json
{
  "collect": "product-card",
  "keyAttr": "data-id",
  "fields": {
    "price": { "selector": ".price", "shadow": true },
    "link": { "selector": "a", "attr": "href", "shadow": true }
  },
  "loadMore": "#more"
}
```

Spider tries the row's ordinary descendants first. If the field has `"shadow":true` and nothing matches, it searches the row's own open shadow root, then those of descendant hosts in tree order. It searches nested roots depth first. Each root runs the whole CSS selector independently, so use `.price` when the card and its price are in separate trees. The first matching element wins even if it lacks the requested attribute. The search stops with an error above 100,000 element visits per sample or 128 nested shadow roots.

Field lookup works with `"includeHtml":false`. By default, HTML capture omits shadow roots. To include them, leave HTML capture enabled and set `includeShadow` on the page or session `capture` command.

- Use `"includeShadow":"flatten"` for native extraction. Spider keeps each host element and replaces its children with the open shadow tree. It fills slots with their assigned nodes or fallback content, including nested slots. Unassigned children drop out. Flattening stops with an error above 100,000 visited nodes or 128 levels of nesting.
- Use `"includeShadow":true` to preserve component boundaries in declarative `<template shadowrootmode="open">` elements. This requires Chromium with `Element.getHTML()` support. Native readers can skip template contents.

Closed roots remain inaccessible. Flattening copies markup, including hidden content and existing form attributes. It doesn't copy typed values into attributes, but the application may already have written them to the page. Treat captures as private, untrusted HTML.

## Read the results

Success writes a JSON object with a `pages` array to stdout. Each entry includes the final `url`, HTTP `status`, `blocked` request count, `scriptErrors` count and `network` array. Check both counts when reviewing a capture. By default, the `html` field contains the serialized DOM unless the plan sets `htmlPath`, which returns that path and writes the DOM as UTF-8. Set `screenshotPath` for a PNG of the visible viewport. A failure returns a nonzero exit code with a short diagnostic on stderr. A file creation error may leave earlier outputs on disk.

- `block` defaults to `["media"]`. Choose from `image`, `font`, `media`, `stylesheet`, `script`, `xhr` and `fetch`. Use `[]` to permit all these types.
- `capture` defaults to `"off"`. Use `"metadata"` for a record of completed responses with URL, resource type, method, status and MIME type. Use `"text"` to include UTF-8 `body` strings for text, JSON and XML responses to XHR and fetch calls. The adapter omits API bodies over 512 KiB or beyond 2 MiB in aggregate and records `"omitted":"limit"`. Pending requests at page close may be absent.
- The plan deadline `timeoutMs` defaults to 30,000 ms with a maximum of 120,000 ms plus cleanup time. Limits include 256 KiB per plan, 256 intercepted requests in total, 12 document requests per page, 4 MiB per decoded response, 32 MiB of decoded responses, 2 MiB of DOM per page and 8 MiB of JSON output. These bounds do not cap Chromium's memory use.

## Read selected API fields

For JSON APIs, use `"capture":"api"` with an explicit list of same-origin paths and scalar field names. For example, this fragment captures IDs and prices from requests already made by the page.

```json
{
  "capture": "api",
  "api": [{ "path": "/items", "fields": ["id", "price"] }]
}
```

Use a [response wait](#wait-for-an-api-response) or the application's completion marker before capture. Only completed XHR and fetch GETs with the exact encoded pathname appear in `network`. The record omits the query, fragment, headers, request body and raw response. By default, Spider reads fields at the root of a JSON object or from each object in a root array of up to 1,000 objects. The `json` result keeps that shape and includes only the named fields. Missing fields become `null`. Select stable, non-sensitive fields. The selected values themselves can contain secrets. Page URLs and DOM captures are separate from these records.

Use 1–16 distinct paths and 1–16 distinct field names per path, following the [row field naming rules](#collect-rows-by-key). The adapter records `omitted` for an unsuccessful or partial response (`status`), a non-JSON MIME type (`type`), invalid UTF-8, malformed JSON or non-scalar selected values (`invalid`), or size and count limits (`limit`). Allow 512 KiB per response and per projection, and 2 MiB of projected JSON per plan.

Integer fields and numeric `waitApi.equals` conditions must stay between −9,007,199,254,740,991 and 9,007,199,254,740,991 inclusive. JavaScript can round two larger IDs to the same number. Spider rejects an out-of-range integer condition before navigation and marks the whole response `"omitted":"invalid"` if any selected integer falls outside that range. Unselected fields do not affect this check. If the API supplies large IDs as strings, match them as strings. Decimal prices still use JavaScript number precision.

### Read a nested array

If `/stock` returns `{"data":{"items":[{"id":7,"price":25}],"total":1}}`, set `itemsPath` to the keys leading to the array. Without it, Spider looks for `id` and `price` on the outer object and returns `null` for both.

```json
{
  "capture": "api",
  "api": [
    {
      "path": "/stock",
      "itemsPath": ["data", "items"],
      "fields": ["id", "price"]
    }
  ]
}
```

The record's `json` is `[{"id":7,"price":25}]`. Spider discards `total` and the surrounding objects. A [query filter](#distinguish-requests-to-the-same-path) still selects the requests, and [`waitApi`](#wait-for-an-api-response) tests the projected rows.

Supply 1–8 case-sensitive keys using the [row field naming rules](#collect-rows-by-key). Each key must belong directly to the current object. Array indexes, wildcards, and dotted paths are unsupported. A missing key, a value other than an array at the end of the path, or any non-object row gives `"omitted":"invalid"`. The same 1,000-row and byte limits apply. An empty array returns `"json":[]` and satisfies only a wait without a field condition.

### Distinguish requests to the same path

A product preview and a selected product can both call `/stock` and return `{"ready":true}`. If only the request identifies the product, add `query` to the path's capture rule. This example lets `/stock?region=EU&sku=blue+pen` satisfy a wait for `/stock` and skips `/stock?region=EU&sku=preview`.

```json
{
  "capture": "api",
  "api": [
    {
      "path": "/stock",
      "query": { "sku": "blue pen", "region": "EU" },
      "fields": ["ready", "price"]
    }
  ]
}
```

Each listed parameter must occur exactly once. Spider compares decoded names and values case-sensitively, treats `+` as a space and ignores extra parameters. Use 1–16 names of up to 64 ASCII letters, digits or `_.~-`. Supply string values of up to 1,024 characters. Keep secrets out of the plan.

The filter applies to `network` and `waitApi`. It leaves page requests and network limits unchanged. API records still omit the query. Omit `query` to capture every request that matches the path.

### Wait for an API response

Use `waitApi` when a page fetches data without updating a visible element. Start the [local example server](#try-it-locally) and run the [stock plan](../examples/browser-api.json).

```sh
./spider browser examples/browser-api.json
```

The [page](../examples/browser-api.html) fetches stock after a click and stores it without changing the DOM. The plan declares `sku` and `available` under `api`, then waits for a response with at least one available product.

```json
[
  { "click": "#refresh" },
  {
    "waitApi": "/browser-stock.json",
    "field": "available",
    "equals": true,
    "timeoutMs": 5000
  }
]
```

Expect `pages[0].network[0].json` to contain both products. The condition selects a response. It leaves the projected rows intact.

```json
[{ "sku": "paper", "available": false }, { "sku": "ink", "available": true }]
```

- Use `"capture":"api"` and an exact `path` from the plan's `api` list. The wait observes requests the page makes. It sends no request of its own. Responses marked `omitted` never match.
- Omit both `field` and `equals` to accept any successful projection. Otherwise choose a declared field and match an exact boolean, finite number or string of up to 1,024 characters. Missing fields and `null` never match. For arrays, any matching object suffices.
- Spider starts watching before navigation and restarts before each interaction, including clicks, typing, scrolling, collection and reloads. When an API wait follows a `click`, `type`, `check` or `select`, Spider first waits for the control to become visible and enabled. A request intercepted before those checks finish cannot satisfy the new wait, even if its response arrives later. Redirects inherit the time of the original request. For example, a background request that starts before a click and redirects to `/price` after it cannot satisfy the click’s `waitApi` action. DOM waits and extractions leave the watch in place.
- Repeated waits for one path advance through completed responses in order. Each path advances independently. If a request fails with HTTP 503 and the application retries it, the wait can match the later success. Spider keeps the failed response in `network` with `"omitted":"status"`. Spider never repeats the control action or retries the request itself.
- Responses from the same path can include background requests or requests from permitted frames. Use a [query filter](#distinguish-requests-to-the-same-path) or a distinguishing response field. If you also need the rendered DOM, follow with a [DOM wait](#wait-for-an-update). The application can update the page after capture.
- Set `timeoutMs` from 1 to 30,000 (default 30,000). The plan deadline still applies. A timeout stops the plan and discards pending files. Use this action in `actions` or `fallbackActions` on browser plans. Interactive sessions lack API projections.

### Wait for several responses from one interaction

If one click loads three batches from the same endpoint, set `minResponses` to 3. A single `waitApi` action then waits for all three matching responses before Spider continues. The default is 1.

For example, suppose a refresh button requests three pages of stock data under `/stock?batch=new`. Each response contains an `items` array. Replace the URL, button selector, and API rule with those for your application.

```json
{
  "capture": "api",
  "api": [
    {
      "path": "/stock",
      "query": { "batch": "new" },
      "itemsPath": ["items"],
      "fields": ["id", "ready"]
    }
  ],
  "pages": [
    {
      "url": "https://example.com/catalog",
      "includeHtml": false,
      "actions": [
        { "click": "#refresh" },
        {
          "waitApi": "/stock",
          "field": "ready",
          "equals": true,
          "minResponses": 3,
          "timeoutMs": 5000
        }
      ]
    }
  ]
}
```

Each response must contain at least one item with `"ready":true`. Ten matching items in one response count once. Repeated successful responses with identical data count separately. To distinguish batches, include a page or item ID in `fields` and check it in `pages[0].network`. The report retains other captured responses, including those that failed the field condition.

The five-second timeout covers all three responses together. A later wait on `/stock` starts after the third match. Choose an integer from 1 to 255. The plan allows 256 requests total, including navigation, assets, and other pages. If the application sends fewer matching responses than expected, the wait times out.

## Authorize assets and frames

Set `"resourceOrigins":["https://static.example.org"]` only for asset hosts you trust. Each of up to eight additional origins must include the scheme and any non-default port. The plan checks that origin's robots rules and crawl delay before loading its first resource. Only script, stylesheet, image, font and media GETs are eligible. The `block` list still applies. Asset requests omit credentials, Set-Cookie is discarded, and redirects must stay on that asset origin. A third-party script runs with the page's privileges and can read its data. Use a separate plan for sensitive sites.

Set `"frames":true` on the plan to allow same-origin subdocuments. To operate inside a direct child, add a `frame` selector to a selector-based action. For example, these actions wait for and read the title in an embedded card.

```json
[
  { "frame": "iframe#card", "wait": "h2" },
  { "frame": "iframe#card", "extract": "h2" }
]
```

A wait follows the selected iframe even when the previous frame stays attached. For example, if a dashboard keeps inactive tabs in memory, use `iframe.active` to wait on the selected tab. A marker on a previously selected tab can no longer finish the wait once Spider detects the switch.

- `timeoutMs` covers finding the frame, loading the child document and meeting the condition across replacements.
- If a child document reloads during a list wait, `stableMs` starts over even when the URL, iframe and initial rows look identical. A same-document history update keeps the timer running. Switching to another frame also restarts the timer. Each replacement must be a direct child on the plan origin.
- A switch away and back between samples can go undetected. The frame can also change between a wait and the next action. Check the child URL and extracted values if the tab can change again.

Spider never repeats clicks, form actions, collections or extractions after a frame detaches.

The extraction reports the child URL. The page HTML still describes the outer document. The 12-document budget includes frame requests. Cross-origin frames remain blocked even on approved asset hosts. Frame actions require an HTTP(S) URL on the plan origin.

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

For authenticated plans, add a positive sign-in check to the session. Spider waits for this marker after opening each page and before running its actions. A missing marker stops the plan and discards pending outputs. Choose a marker that appears only on authenticated pages. Use additional waits after navigation actions as needed.

```json
{
  "session": {
    "loadPath": "/private/shop.json",
    "require": { "wait": "#account", "text": "Signed in", "timeoutMs": 5000 }
  }
}
```

Treat snapshots as credentials. Use a private directory outside the repository. On Linux the loader requires an owner-only regular file owned by the current user, with one hard link and no final symlink. It rejects other origins and files over 1 MiB. Outputs are created exclusively with owner-only permissions. Existing files are never overwritten. Reports omit cookie headers, but page content, screenshots, query strings and API bodies can contain secrets.

## Network boundaries

Spider reads `/robots.txt` without cookies and applies `BloodSpider` rules, including crawl delay, before requesting pages and assets. A 404 or 410 means there are no rules. Other unsuccessful robots checks stop the plan. The sandboxed Chromium context stays offline. Node issues GET requests only and checks every redirect destination. The default policy limits requests to the page origin and disables subframes. [Explicit grants](#authorize-assets-and-frames) can permit asset origins and same-origin frames in a plan. Service workers, WebSockets and downloads remain disabled. Only run trusted plans and URLs. GET requests can still change application state. Local and private addresses are usable, and URL checks cannot prevent DNS changes. Use network isolation for sensitive environments.

Chromium reports offline network status because Spider supplies each allowed response separately. Applications that require online status, streaming, cross-origin frames or POST may render incompletely.

Run `node --test renderer/browser-*.test.mjs` to compare option selection, collection, frame waits, and response filters with direct Playwright calls on local fixtures.

Run `python3 scripts/browser.py ./spider` or `python3 scripts/browser.py --adapter-only` to check redirects, scripts, API calls, sessions, dynamic lists, shadow roots, output files, and blocked requests against two loopback servers. Run `python3 scripts/browser_smart.py` with the native binary built to focus on selective browsing, pooled isolation, authenticated state, frames, assets and API projections. The full binary test also runs `discover` and `article` on the saved field notes.
