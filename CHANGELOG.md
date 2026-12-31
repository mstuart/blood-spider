# Blood Spider 0.29.0

## Keep source examples and exact links

Convert a page with [`markdown`](https://github.com/mstuart/blood-spider/blob/v0.29.0/docs/query.md#convert-a-page-to-markdown) to retain common code fence labels and literal hashes at the end of headings. Link destinations with parentheses now use Markdown escapes. A reader can distinguish `/help(new)` from `/help%28new%29`. Treat language labels as untrusted if a downstream renderer runs plugins.

When you use `--main` on a link-heavy page, Spider looks for an explicit story body, a nearby headline and closing paragraphs. [Review the results on 388 known pages](https://github.com/mstuart/blood-spider/blob/v0.29.0/benchmarks/webmain/STRUCTURE.md).

## Require a single value in a rendered row

Set `"required":true` on a [browser collection field](https://github.com/mstuart/blood-spider/blob/v0.29.0/docs/browser.md#require-a-single-price-per-row) to require one nonblank match per selected row. Spider waits through temporary duplicates or missing values. If a problem persists through the sampling window, the action fails. Plans and live sessions support the same option.

## Stop a worker during a stalled renewal

[Python pipeline workers](https://github.com/mstuart/blood-spider/blob/v0.29.0/docs/pipeline.md) now count the claim or renewal round trip against the lease. A worker reserves 250 ms to stop and reap its child. Review the lease duration if your coordinator responds slowly.

## Enforce batch timeouts in all three clients

The [Python, Node.js and Rust clients](https://github.com/mstuart/blood-spider/blob/v0.29.0/docs/integrations.md) now wait for the output pipes to close within the batch deadline. Use `exec` when a wrapper starts Spider. A separate helper that inherits a pipe can keep running after the client times out.

## Read notes attached to Word paragraphs

The [document adapter](https://github.com/mstuart/blood-spider/blob/v0.29.0/docs/documents.md) appends referenced footnotes and endnotes after the body of a DOCX file. It emits each note once and identifies the first paragraph that referred to it. Check `issues` for notes without extractable text.
