# Blood Spider 0.26.0

## Catch a change of label even when the input stays put

[Saved layouts](https://github.com/mstuart/blood-spider/blob/v0.26.0/docs/adaptive.md#check-a-form-field-against-its-label) can now detect a switch from an adult fare to a child fare when the label wraps the input. For a control without an individual label, Spider can also check the nearest fieldset legend. The CLI reuses the original HTML in existing snapshots.

## Read prices from web components

Set `"shadow": true` on a [collection field](https://github.com/mstuart/blood-spider/blob/v0.26.0/docs/browser.md#collect-rows-by-key) to look inside open shadow roots when the usual lookup finds nothing. Spider searches within the current row. Closed roots stay inaccessible.

## Check selectors that depend on whitespace

Native CSS `:empty` now excludes elements containing whitespace. This can change results when a page includes indented elements. Use `--repair-html` on saved documents to distinguish repeated spaces from nonbreaking spaces in class names. [Compare the 111 targeted checks with Chromium](https://github.com/mstuart/blood-spider/tree/v0.26.0/benchmarks/css_selectors).

## Keep article references and read deeper pages

The [main content filter](https://github.com/mstuart/blood-spider/blob/v0.26.0/benchmarks/webmain/REFINEMENT.md) can retain a bibliography in an article footer and remove redundant formatting from deeply nested pages. It improved five results on 176 development pages. The other 171 stayed the same.

## Recover expired work sooner

A [local frontier worker](https://github.com/mstuart/blood-spider/blob/v0.26.0/docs/frontier.md) waiting for a crawl delay now checks for earlier lease expirations and newly available work. The queue format stays the same.

A [separate comparison of 72 crawls](https://github.com/mstuart/blood-spider/tree/v0.26.0/benchmarks/window_tail) shows how a few slow requests affect a four-connection client. It reports the full command time and the time the server spent handling the child requests.
