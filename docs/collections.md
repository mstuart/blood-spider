# Read a list or directory

Use `spider collection` for a directory, schedule or search result page where short links carry most of the information. The [article reader](articles.md) can discard those links when it looks for a story. If you need the destination of each link or a separate value for each price, [select fields](pages/guide.md) instead.

A layout can call a `div`, `section` or `table` `not-footer` to distinguish it from the footer. Spider checks the other class and ID tokens on these containers before keeping them. The name does not override hidden content, a `footer` element or a navigation role. [Review the archive example](../benchmarks/webmain/LISTINGS.md) before using this rule on a new site.

The collection reader favors recall. It may keep filters, promotions or other unrelated text inside the main section. Check a sample before indexing a whole site. The [directory benchmark](../benchmarks/collections/README.md) shows how much extra text each reader kept.

## Read a saved schedule

From a source checkout, [build Spider](pages/start.md#build-the-cli) and run this command on the [ferry schedule](../examples/collection.html).

```sh
./spider collection examples/collection.html
```

The page contains a navigation link, two visible departures, a canceled departure marked `hidden` and a footer. Check that the output has three text blocks.

```json
{
  "text": "Ferries\n\nWest Pier 08:30\n\nNorth Pier 09:15",
  "blocks": 3,
  "region": "main"
}
```

Add `--text` to print the blocks separated by blank lines. Use `--output FILE` to write either representation to a separate file.

## Check which region supplied the text

- `main` means Spider found one visible outer `main` or `role="main"` landmark with text. Nested main landmarks belong to the outer one. Check the page for useful entries outside that region.
- `document` means the landmark was absent, empty or ambiguous. Spider reads the document and filters common navigation, sidebars and other page furniture. It can include unrelated links or skip entries with misleading labels.

Spider reads static HTML in document order and collapses whitespace within each block. A block can be a heading, a list item or a table cell. The block count can differ from the number of products or departures. A successful read means the page yielded text. It does not establish that every entry is present.

A catalog or event grid sometimes sits inside one large form. Spider can retain the entries when the form is a main landmark, contains one or wraps two or more article, list item or table row elements, including rows and list items identified by role. It filters labels, form controls and text marked inactive. Review output before sharing it. These filters cannot redact personal information from ordinary page text.

Spider cannot infer visibility from external stylesheets. If a page adds results with JavaScript, [save the rendered HTML](browser.md) first. Use [keyed browser collections](browser.md#collect-rows-by-key) to keep entries that disappear from the page while scrolling.

## Read many saved pages

Send one JSON string per line. The second page below has only navigation. It keeps its position with `ok: false`, an empty collection and a process exit code of `1`.

```sh
printf '%s\n' '"<main><ul><li>North</li><li>West</li></ul></main>"' \
  '"<nav>Home</nav>"' | ./spider batch collection
```

The `collection` key contains the same object as a single read. An invalid frame returns `error` instead. See the [batch limits and exit codes](pages/api.md#process-saved-pages-in-a-batch) and [client methods](integrations.md#choose-an-operation).

## Crawl and replay a directory

Replace the URL with a directory you have permission to crawl. Write private journal data and output to different paths.

```sh
./spider crawl https://example.org/directory/ --depth 1 --limit 10 \
  --collections --stream --journal directory-run > live.jsonl
./spider export directory-run --collections > replay.jsonl
```

Each nonempty page produces one record with `source` and `collection`. Spider omits empty pages and preserves discovery order. It still follows eligible links on pages that have no collection text. The [journal replay](offline.md) reads saved HTML without a network request.

Use `--collections` on its own. You cannot combine it with `--articles`, `--discover`, a selector or a schema. A buffered crawl defaults to a JSON array. A stream or journal export uses JSON Lines.

## Reuse a parsed document in Blood

```blood
test "read departures" {
    let html = "<main><ul><li>North</li><li>West</li></ul></main>"
    let page = spider.Document.parse(html)?
    let result = page.collection()?
    assert result.r#region == "main"
    assert result.text == "North\n\nWest" && result.blocks == 2
}
```

Use `spider.collection(html)?` for a single operation. Blood reserves `region`, so the field is spelled `r#region` in Blood and `region` in JSON.

## Omit menus and filters

If the list includes filter labels, sorting links or a second menu inside the content, compare these two runs.

```sh
./spider collection examples/catalog-controls.html --text
./spider collection examples/catalog-controls.html --text --filter-controls
```

In [a replay of 90 previously measured pages](../benchmarks/controls/README.md), filtering raised mean precision from 0.6838 to 0.7284 and lowered recall from 0.8924 to 0.8823. Seven pages had a lower F1 score.

The first run includes “Sort by price” and “Next”. The second keeps the heading and both titles. Spider looks for roles, element names and markers in classes and IDs. It can mistake a useful link styled as a button for a control. It falls back to the full text if filtering leaves no text, changes the selected region or removes more than 60% of the nonspace characters.

Add `--filter-controls` to `batch collection`, `crawl URL --collections` or `export DIR --collections` to apply it to every page. The option affects the text you receive. Spider still follows links from the unfiltered document. Blood callers can use `spider.collection_filtered(html)?` or `page.collection_filtered()?`.

## Read larger saved pages

Use `spider collection FILE --large-file` for a trusted local UTF-8 file up to 4 MiB. This also works with `article`. Spider builds the document tree before checking the node count, so a densely marked up file can use substantially more memory than its size on disk. For a [batch](pages/api.md#process-saved-pages-in-a-batch), run `spider batch collection --large-file`. The encoded JSON string, including quotes and escapes, must still fit in 4 MiB. Network and rendered pages retain the 2 MiB HTML limit.

## Handle empty pages and limits

The single-page command exits with `0` for nonempty text and `1` for an empty result. An empty result has zero blocks. With `--text` it writes no bytes. Exit `2` signals a command, input or processing failure. By default, Spider accepts up to 2 MiB of UTF-8 HTML, 100,000 descendants, 1,024 levels of visited elements and 20,000 nonempty text blocks.
