# Blood Spider 0.31.0

## Resolve relative links in saved feeds

Use `./spider seeds examples/import/relative.xml --from feed --base-url https://example.org/feeds/latest.xml` when the XML needs a starting URL. Spider resolves each RSS or Atom link against its inherited `xml:base` and the URL you supplied. It reads the local file without making a request. See the [feed example](https://github.com/mstuart/blood-spider/tree/v0.31.0/examples/import).

## Select several options at once

Send `{"select":"#topics","values":["music","art"]}` in a [browser plan](https://github.com/mstuart/blood-spider/blob/v0.31.0/docs/browser.md#select-several-options). Spider waits for the whole set before changing the selection. Use `[]` to clear it. Live sessions accept the same `values` array.

## Keep the original separators in HTML attributes

With `--repair-html`, a nonbreaking space in a link's `rel` value stays part of the token. This can change which links a selector finds. Default parsing stays the same. [Check the examples against Chromium](https://github.com/mstuart/blood-spider/tree/v0.31.0/benchmarks/css_selectors).

## Read speaker notes from a slide deck

Use `python3 -m spider_extract read slides.pptx --speaker-notes` to include [presenter notes](https://github.com/mstuart/blood-spider/blob/v0.31.0/docs/documents.md#include-private-speaker-notes) in slide order. Review them before you share the output. The reader still excludes notes by default.

## Reject ambiguous replies in Node.js

The [Node.js client](https://github.com/mstuart/blood-spider/tree/v0.31.0/bindings/javascript) now rejects duplicate JSON fields in batch and session replies. A malformed worker can no longer hide a drift warning by repeating a field with a different status. If a session receives such a reply, it closes. Inspect the worker before opening another session.
