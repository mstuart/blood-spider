# Query HTML with Blood Spider

Use a query plan to follow elements through several selections and return a JSON array of values. This is useful for inspecting a page before writing a checked [extraction contract](pages/api.md).

```sh
printf '%s\n' '{"steps":[{"text":"Field Notes"},{"closest":"article"},{"css":".price::text"}]}' > plan.json
./spider query examples/original.html --query plan.json
```

The result includes the number of returned strings. A query with no matches returns an empty array and a count of zero.

```json
{ "count": 1, "values": ["29.00"] }
```

For interactive use, run `./spider shell examples/original.html`. Enter `css article::attr(data-sku)`, `xpath //h1` or a complete one-line JSON plan. Enter `quit` to finish.

## Choose elements

The required `steps` array starts at the document root. Each step acts on the previous results. An empty array selects the root. Set the optional top-level `remove` CSS selector to strip entire subtrees before selection, for example `"remove":"nav,aside,.ad"`. Each step keeps the first occurrence of a node when scopes overlap.

| Step                                                 | Action                                                                                                                    |
| ---------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------- |
| `{"css":"article > h1"}`                             | Select matching descendants in each scope with bsoup CSS. Use `:scope` for the scope itself.                              |
| `{"xpath":".//a[contains(@href,'book')]"}`           | Evaluate a path within each scope. Both `//` and `.//` stay in that scope.                                                |
| `{"text":"notes","partial":true,"ignore_case":true}` | Search the direct text of descendant elements. Text matches are exact by default. Case folding for literal text is ASCII. |
| `{"regex":"^FN-[0-9]+$","attr":"data-sku"}`          | Search a named attribute using Blood regex syntax. Omit `attr` to search direct text.                                     |
| `{"axis":"parent"}`                                  | Move through the tree, skipping non-element nodes.                                                                        |
| `{"closest":"article"}`                              | Keep each matching element or its nearest matching ancestor.                                                              |
| `{"filter":"a[href]"}`                               | Test the current elements against CSS.                                                                                    |
| `{"at":0}`                                           | Keep one element by zero-based index across the current results. An out-of-range index returns no elements.               |
| `{"similar":20}`                                     | Find other elements with a structural similarity score of at least 20 percent. Select a single reference element first.   |

Both text and regex searches accept `attr`, `clean` and `ignore_case`. Cleaning defaults to true and collapses ASCII whitespace and nonbreaking spaces. Set `clean` to false for literal spacing. Only text searches support `partial`. Regex searches match anywhere unless anchored.

Available axes include `parent`, `ancestors`, `children`, `descendants`, `siblings`, `next`, `previous`, `following` and `preceding`. The last four operate on siblings. Ancestors and preceding siblings start with the nearest element.

Similarity requires equal tag names, depth, parent tag and grandparent tag. Each reference attribute except `href` and `src` contributes 100 points for an exact match, 25 for a shared name and zero if missing. The score is the average. A reference without scored attributes uses structure alone. Changing `similar` to zero disables attribute filtering. This is a discovery tool. Validate important results with a contract and an independent witness.

### Read the page language

Use `:scope::attr(lang)` to read the language declared on the page's `<html>` element.

```sh
printf '%s\n' '"<!doctype html><html lang=fr><body>Bonjour</body></html>"' | ./spider batch css ':scope::attr(lang)'
```

The values are `["fr"]`. At the start of a query, a standalone `:scope` selects `<html>` when it's the only top-level element. For a fragment such as `<p>A</p><p>B</p>`, it keeps the whole fragment in scope. After a step selects elements, `:scope` refers to each selected element. In a contract with a row selector, it refers to the current row.

## Choose values

Set top-level `get` to choose a projection.

| Value                  | Output                                                                                    |
| ---------------------- | ----------------------------------------------------------------------------------------- |
| `text` (default)       | Trim each descendant text fragment and join fragments with a space.                       |
| `direct`               | Concatenate immediate text children, preserving spacing.                                  |
| `clean`                | Collapse whitespace in the default text output.                                           |
| `raw` or `block`       | Use bsoup text or block-aware text with line breaks.                                      |
| `tag`                  | Element name.                                                                             |
| `attr`                 | Value of the top-level `attr` name, trimmed. Skip missing attributes.                     |
| `links`                | Collect trimmed `href` values from selected or nested `a` and `area` elements.            |
| `html` or `inner_html` | Serialize the element or only its contents through bsoup. HTML can contain active markup. |
| `css` or `xpath`       | Generate a positional path from the document root. Removing subtrees changes positions.   |

Add `"matches":"[0-9]+"` to extract each non-overlapping whole regex match from each projected string. Add `"unique":true` to keep only the first occurrence of each final value.

The optional `base` on `links` or `attr` resolves references into HTTP(S) URLs and removes fragments. Invalid targets, unsupported schemes and credentials are skipped. Absolute links may belong to another origin. The query engine never requests these URLs. Without a base, attribute values can contain any scheme.

```json
{
  "steps": [{ "css": "article" }, { "filter": "[data-sku]" }],
  "get": "links",
  "base": "https://example.org/catalog/",
  "unique": true
}
```

### Preserve query parameters

In an HTML attribute, `/tickets?date=today&region=US` keeps the literal `&region=US`. The same applies to parameter names such as `&currency=EUR` that start with a legacy entity name. The CSS, XPath and link readers now agree on those values. An explicit `&reg;` still decodes to `®`. Text outside the attribute follows ordinary HTML text rules.

Check for duplicate attributes if a saved link differs from the browser. In 0.24, a tag with two `href` values can produce a different destination. This is especially hard to detect when a literal character and a reference decode to the same text.

[Compare the projected values with lxml](../benchmarks/attributes/). If a tag needs more than 128 attribute repairs, Spider stops with a limit error.

CSS paths generated for a fragment now start with a selector for a top-level element. This avoids matching an identical path inside another element. Generate a new path if the document structure changes.

### Use identifiers copied from a browser

Use `"#" + CSS.escape(id)` in the browser to build an ID selector. Keep the final space if the escaped name ends in a backslash followed by a space. Some exports include spaces in IDs even though HTML disallows them.

```sh
printf '%s\n' '<b id="fare ">Express</b><b id="fare�">Local</b>' > fares.html
./spider extract fares.html --css '#fare\ ::text' --values
printf '%s\n' '{"steps":[{"css":"#fare\\ "}]}' > fare.json
./spider query fares.html --query fare.json
```

Both commands select `Express`. Shell single quotes preserve the backslash. JSON requires two backslashes to represent one. Earlier versions trimmed the escaped space and could select the ID ending in the replacement character `�`.

For classes, pass one token at a time to `CSS.escape()`. In `class="fare express"`, the space separates two classes. Use `.fare.express` to require both.

### Terminal selectors

A final CSS step can use `a::attr(href)` or `h1::text` in place of a separate projection. These also work in field definitions and direct CSS extraction. A projection applies to the whole selector. The text projection uses Spider's joined text.

XPath supports element steps, `*`, existence checks, `=`, `!=`, `contains`, and `starts-with` on attributes, `text()` or `.`, and one positive position or `last()` per step. Predicates run from left to right. An attribute endpoint such as `//a/@href` works in both queries and extraction. Query plans additionally recognize terminal `/text()` and `//text()` as the direct and joined projections. Each produces one string per matched element.

Spaces, tabs, and line breaks can separate a function name from its parentheses. For example, `//li[last ( )]/@id` selects the same IDs as `//li[last()]/@id`. Keep the two slashes in `//` together. Quoted strings keep their spaces, so `[text()='A  B']` and `[text()='A B']` test different labels. Use `[normalize-space(.)='A B']` to accept both.

For example, `//li[1][not(@hidden)]` first finds the first item under each parent and then drops it if it has `hidden`. To find the first item without that attribute, use `//li[not(@hidden)][1]`. If the first item is hidden and the second is visible, only the second expression returns a value. [Compare both forms with lxml](../benchmarks/positions/README.md).

Use `|` to combine selectors that end in the same projection. The native engine returns each matched element once in document order. Different elements with the same text still produce separate values. The 32-step limit applies to the entire union.

```blood
let titles = doc.xpath("//h2 | //h1")?
let ids = doc.xpath("//aside/@id | //article/@id")?
```

A pipe inside a quoted value remains literal. Use [XPath 1.0](xpath.md) for mixed attribute endpoints such as `//img/@src | //a/@href`, arbitrary XPath functions or other axes such as `following-sibling::article`.

Wrap a single attribute or text test in `not(...)` to exclude matching elements. For example, `//article[not(@hidden)][not(@data-stock='sold')]/@id` includes listings that lack both attributes. Use `[@data-stock!='sold']` to require a stock attribute. With multiple direct text nodes, `[text()!='Red']` matches if any node differs from `Red`, while `[not(text()='Red')]` matches if no node equals `Red`.

### Select one match across several parents

Use `(//li)[1]` for the first item in document order across all lists in the current scope. Use `//li[1]` for the first item under each parent. In a contract, Spider evaluates the group separately for each row.

```html
<ul>
  <li hidden>Ad</li>
  <li>Metro</li>
</ul>
<ul>
  <li>Bus</li>
  <li>Ferry</li>
</ul>
```

| XPath                     | Values          |
| ------------------------- | --------------- |
| `//li[1]`                 | `["Ad", "Bus"]` |
| `(//li[1])[last()]`       | `["Bus"]`       |
| `(//li)[1][not(@hidden)]` | `[]`            |
| `(//li)[not(@hidden)][1]` | `["Metro"]`     |

To get the first link destination, use `(//a/@href)[1]`. Spider skips links without an `href` before counting. With `(//a)[1]/@href`, Spider selects the first link and returns no value if that link lacks an `href`.

Each union branch can start with one parenthesized path followed by predicates. The group counts as one additional step. An element group accepts the same predicates as an element step and can lead to another step, as in `(//ul)[2]/li[1]`. A grouped attribute accepts only a positive position or `last()` and ends the path. For nested groups or a union inside parentheses, use the [XPath 1.0 command](xpath.md).

To [compare grouped selections with lxml](../scripts/xpath_groups.py), run `python3 -I -B scripts/xpath_groups.py ./spider` from the repository root with lxml installed.

### Read a value from a parent or sibling

After matching an element, use `/..` to select its parent. In the sample page, the heading identifies a product. The first command reads the SKU from the enclosing article. The second finds the first price under that article.

```sh
./spider extract examples/original.html --xpath "//h1[.='Field Notes']/../@data-sku" --values
./spider extract examples/original.html --xpath "//h1[.='Field Notes']/../span[@itemprop='price'][1]" --values
```

The commands return `["FN-01"]` and `["29.00"]`. If several headings match in one article, the parent step returns that article once. Parents appear in document order.

You can repeat `/..` to move up several levels. Each step counts toward the 32-step limit. A path can return the element where the XPath step started, including a contract row. Moving above that element or reaching the document node yields no match. To move outside the current scope in a query plan, add a separate `{"axis":"parent"}` step.

Native XPath rejects a leading `..`, `//..` and predicates attached directly to `..`. Put predicates on an element step, as in the price example.

To [compare parent selections with lxml](../scripts/xpath_parent.py), run `python3 -I -B scripts/xpath_parent.py ./spider` from the repository root with lxml installed.

### Find the nearest enclosing element

Use `//h1/ancestor::article[1]/@data-sku` to find the nearest article around a heading, even when the heading sits inside several wrappers. To skip articles without a SKU, put the attribute test first, as in `//h1/ancestor::article[@data-sku][1]/@data-sku`.

```html
<article id="outer" data-sku="FN-01" lang="en">
  <article id="inner">
    <header><h1>Field Notes</h1></header>
  </article>
</article>
```

For this heading, `//h1/ancestor::article[1]/@id` returns `["inner"]`. Positions on the ancestor axis count outward from each heading. Use `[last()]` to reach the outermost matching article. With `(//h1/ancestor::article)[1]/@id`, Spider combines the matches in document order before counting, so the result is `["outer"]`.

Use `ancestor-or-self::` to include the starting element. For example, `//h1/ancestor-or-self::*[@lang][1]/@lang` reads the language on the heading or its closest ancestor with a `lang` attribute. Append either axis to an element step with a single `/`. Use a tag name or `*` after `::`. Each walk stops at the current query scope or contract row. Shared ancestors appear once in document order.

To [compare ancestor selections with lxml](../scripts/xpath_ancestors.py), run `python3 -I -B scripts/xpath_ancestors.py ./spider` from the repository root with lxml installed.

### Match labels split across elements

Use `//a[normalize-space(.)='Buy now']/@href` to find a link even if its label contains nested elements and extra spacing. In a predicate, `.` concatenates descendant text in document order. It adds no spaces between fragments, so `Bu<b>y</b> now` matches `Buy now` and `Buy<b>now</b>` matches `Buynow`. This test leaves the final projection unchanged.

```html
<a href="/checkout"> Buy <strong>now</strong> </a>
```

| Predicate                              | Result for this link                                   |
| -------------------------------------- | ------------------------------------------------------ |
| `[text()='Buy now']`                   | No direct text node contains the whole label.          |
| `[.='Buy now']`                        | The leading and trailing spaces prevent a match.       |
| `[normalize-space(.)='Buy now']`       | Matches. The attribute projection returns `/checkout`. |
| `[contains(normalize-space(), 'now')]` | Matches the text inside `strong`.                      |

`normalize-space()` and `normalize-space(.)` have the same meaning. They trim and collapse runs of spaces, tabs, carriage returns and line feeds. A nonbreaking space stays intact. `normalize-space(text())` uses only the first direct text node. `normalize-space(@title)` uses the attribute value. A missing node or attribute converts to an empty string. Use `[not(normalize-space(.))]` to select elements with no nonblank descendant text.

When a query plan uses `remove`, adjacent text fragments become one text node for XPath predicates. For example, in `<p>Pay<i class="ad">Ad</i> now</p>`, removing `.ad` makes `//p[text()='Pay now']` match. The reader inserts no spaces. A remaining element or comment still separates text nodes. Use `.` to compare the whole label across those boundaries.

[Compare these predicates with Chromium and lxml](../benchmarks/xpath_strings/).

Ancestor steps and string predicates share a budget of 1,000,000 additional node visits per query or field evaluation, including union branches. String predicates can read up to 16 MiB of input text within that evaluation. Exceeding either bound returns `Limit` and discards partial matches.

Predicate order determines which text counts toward those limits. Use `//section[last()][normalize-space(.)='Total']` to check only the last section under each parent. If its label differs, that parent contributes no match. Use `//section[normalize-space(.)='Total'][last()]` to read every section and keep the last match under each parent.

To [compare both orders with lxml](../scripts/xpath_last.py), run `python3 -I -B scripts/xpath_last.py ./spider` from the repository root with lxml installed. The script also checks that selecting large nested sections still triggers the text limit.

## Reuse a parsed document in Blood

```blood
let doc = spider.Document.parse("<article><h1>Field Notes</h1><b>29.00</b></article>")?
let titles = doc.css("h1::text")?
let prices = doc.xpath("//article/b")?
let labels = doc.query([
    .Text(spider.Search { pattern: "notes", partial: true, ignore_case: true }),
    .Closest("article"),
    .Css("b"),
], spider.Projection { get: "clean", unique: true })?
```

Use `spider.Document.without(html, "script,style,aside")?` to prepare a cleaned tree. Use `spider.query_json(html, plan)?` for the same encoded result as the CLI.

Plans allow up to 128 KiB and 32 steps, with 512 bytes per selector or regex. HTML is limited to 2 MiB and 100,000 descendants. Queries bound repeated traversal, allow 10,000 intermediate elements, and return up to 1,000 strings totaling 4 MiB before JSON encoding. The `matches` option accepts projected strings up to 64 KiB each. Invalid plans fail with `Contract`, malformed CSS or regex with `Selector`, and unsupported paths with `XPath`. Exceeding a limit raises `Limit` and discards partial results.

## Read the body of a story

Use `prose` to read a story as text or Markdown. By default, it skips the headline, photo captions, menu and footer. Add [`--include-title`](#include-the-story-heading) to put the headline above the body. Use [`article`](articles.md) for separate metadata fields such as the title and author. For manuals, schedules and other reference pages, try [main Markdown](#keep-the-main-content) first.

From the repository root, read the [ferry announcement](../examples/prose.html) as plain text or Markdown.

```sh
./spider prose examples/prose.html
./spider prose examples/prose.html --markdown
```

Both commands omit the headline and the newsletter prompt. The Markdown output keeps the emphasis, section heading and link.

```md
The ferry leaves the **east pier** every half hour.

## Last crossing

Check the [timetable](/timetable) before you leave.
```

### Include the story heading

```sh
./spider prose examples/prose.html --include-title
./spider prose examples/prose.html --include-title --markdown
```

The first command prints `Crossing times` on its own line immediately above the first paragraph. The second adds `# Crossing times` and a blank line before the Markdown shown above. Spider uses the visible heading text and escapes Markdown punctuation.

Spider looks for one visible, unlinked `h1` before the first selected block in the same `article`, `main` or marked story body. A heading in a `header` or `hgroup` can qualify. A page heading outside a nested article and the HTML `title` element cannot supply the headline.

If the heading is missing, ambiguous, longer than 512 UTF-8 bytes after whitespace cleanup or already present as a body block, you still get the original body. A heading alone produces no output and exit code `1`.

### Check which paragraphs Spider kept

Spider scores sections by how many words appear outside links. It favors a substantial article body over more general containers. A small group of sharing controls, comments or recommendations can drop out even inside the selected section. This can remove useful paragraphs from discussions and omit a story split across several articles. Compare a few pages with the full Markdown output.

A blog post may share a page with a long discussion. If the first pass returns no blocks, Spider looks for a single `BlogPosting` article with a clearly labelled text body. It can keep long lines around embedded posts and leave out the replies. Use a separate selector if you need the conversation.

A rendered Markdown article can contain headings and lists made entirely of links. Spider keeps those links and short table cells when a `markdown` or `markdown-body` wrapper sits directly inside `<article>` and contains at least two paragraph elements. Check resource lists for unwanted links. Keep navigation in a separate `<nav>` when preparing HTML for extraction.

Deeply nested copies of bold or italic formatting can push a short page past the Markdown depth limit. Spider removes redundant emphasis and deeply nested `span` and `font` wrappers in affected prose blocks. It keeps links and code. If a page still reaches the limit, try plain text and check for missing passages.

Some sites wrap a complete story in a form. If the first pass finds no prose, Spider looks for a single clearly marked story. On a page with one Web Forms postback, it can also use a dominant group of paragraphs and quotations. It checks for a direct hidden `__VIEWSTATE` field without reading its value. It never submits the form.

A layout table can put a story in a single cell next to a menu. If Spider finds no ordinary paragraph group, it looks inside the cells of a POST form. It needs at least three substantial passages with 60 words in total. They must account for at least three quarters of the qualifying text. Competing groups, visible form controls, and data-table headings rule out this step. Spider keeps each cell separate. It also checks inside paragraphs and quotations for navigation, widgets, and offscreen text before keeping them. [Check the layouts and exclusions](../benchmarks/postback_layouts/README.md).

For long stories in older Web Forms pages, Spider can recognize a heading followed by a paragraph with several substantial lines. It also checks for a titled main column beside separate search and poll controls. It keeps the article text and leaves those controls behind.

A questionnaire or a page with several forms may still return no text. For a broader result, try `./spider markdown page.html --main` and compare it with the original. The [mixed-page example](../examples/README.md#read-a-mix-of-stories-and-tables) retries only an empty result. On [5,593 development pages](../benchmarks/prose_regions/README.md#retry-empty-results-in-061), the second read returned text on all 293 empty pages. On 57 of those pages the word F1 score stayed below 0.5. Review the extra text before you import it.

For a product description inside a Web Forms page, Spider can recognize a separate search form beside the product form. The first link in `ul.tabs` must point to the first panel in the adjacent `div.tab-content`. Spider looks for a description with at least 180 words that accounts for at least three quarters of the text it counted. It skips the other panels. Check the result before using this fallback across a catalog.

For a shorter description or a different tab order, select the panel directly. Check the tab order and the ID suffix in your saved HTML first. This selector requires a description panel immediately inside the tab container and reads only its direct paragraphs.

```sh
printf '%s\n' '<form method="post"><nav class="tabs"></nav><div class="tab-content"><div id="itemDescription"><p>Oak frame.</p><p>Two shelves.</p></div><div id="itemReviews"><p>Five stars.</p></div></div></form>' > item.html
./spider extract item.html --css 'form[method=post] .tabs + .tab-content > div:first-child[id$=Description i] > p' --values
```

You should see `["Oak frame.","Two shelves."]`. The review stays out of the result.

Some older pages alternate paragraphs with long passages in `font` or `span` tags. Spider can add those passages when they share the selected paragraphs’ container and have little linked text. Check that your opening paragraph survived. If a page groups other topics in that container, select the story directly.

For a forum page that returns only a short author line, check how many posts the page contains. Spider can recover a single post with a distinct body and skip a leading image attachment. To read multiple replies, select each post separately. For example, if each post uses `.postbody` with a direct child named `.content`, run `./spider extract thread.html --css '.postbody > .content' --values`.

Older stories sometimes put the whole article in one `<div>` with line breaks and a short paragraph, such as a dateline. Spider keeps the surrounding text when it finds one clear block with substantial unlinked text and no competing article marker. On pages without landmarks, it can also trim short, link-heavy text outside a group of paragraphs.

Check the first and last paragraphs against the page before processing an archive. On [1,171 older articles](https://github.com/mstuart/blood-spider/blob/main/benchmarks/daniel/LAYOUTS.md), `article --text` scored higher overall than `prose`. The latter returned no body on eight pages. On [625 Russian news pages](https://github.com/mstuart/blood-spider/blob/main/benchmarks/ispras/RESULTS.md), Spider 0.44 returned prose on every page. On one page, recovering sentences around a quotation gained 121 matching words and 28 extra words. Check for partial stories even when the reader succeeds.

The plain reader writes one line per selected block. A quotation or a list item can include several paragraphs. The Markdown reader keeps inline markup and uses bullets for list items. An empty result exits with code `1`. Add `--output FILE` to save a result. Use `--large-file` for a regular saved file of up to 4 MiB. Network input retains the 2 MiB HTML limit.

When a page contains one unambiguous JSON-LD story, Spider can use its `articleBody` to locate the end of a story. It checks that both ends align with visible blocks and that most four-word sequences match in order. It keeps a substantial lead even if the metadata starts later. Only visible blocks supply the output. An excerpt can still omit a continuation in a different layout. Check the last paragraph against the page.

### Keep a table in a story

For a timetable with a caption and linked stops, [read the connection table](../examples/README.md#read-a-timetable-with-a-correction). In that example, `prose --markdown` keeps the caption, route links and the active boarding point in each row. A selector for the whole cell also includes crossed-out text. Query the current value directly before importing it.

Spider checks wide tables for column headers and populated cells before accepting a caption and linked row labels. A layout table, a form control in a cell or a mostly empty grid can still prevent selection. Try `markdown --main` to inspect the broader page.

Use `prose --markdown` when the reader needs to see which value belongs to each row. Try the [ferry counts](../examples/prose-table.html) from the repository root.

```sh
./spider prose examples/prose-table.html --markdown
```

Between the opening and closing paragraphs, check the route names against the counts.

```markdown
| Route | Cars | Buses |
| ----- | ---- | ----- |
| North | 41   | 3     |
| South | 29   | 5     |
```

Plain `prose` puts those cells on one line. For a calculation, select the column directly. This prints `["41","29"]` in route order.

```sh
./spider extract examples/prose-table.html --css 'tbody > tr > td:nth-child(2)' --values
```

Spider looks for a rectangular table with 2 to 16 columns and a first row of `th` cells. A cell can contain inline code or a single paragraph around its value. That paragraph can include a custom element with visible text such as `<local-time>noon</local-time>`. Nested tags or interactive controls inside the custom element rule it out.

A short table like the ferry counts needs at least two data rows and substantial paragraphs immediately before and after it, all directly inside an `article`. Tables with [linked row headings](#keep-links-between-paragraphs) can qualify in other story layouts. Larger tables can qualify outside an article with at least eight populated rows and 32 unlinked words or numbers in the body. A table with many links, a caption, merged cells, hidden rows or controls can fall back to individual text blocks. For a missed table, compare `./spider markdown page.html` with the original HTML before relying on row order.

A table can also use `<td><strong>Label</strong></td>` for every heading. Spider keeps this layout between substantial paragraphs under `article`, `article > div.entry-content` or `article > div.entry-body > div.entry-content`. Links and mixed heading formats rule out this fallback. The Markdown table keeps an empty header row because the original cells contain data.

### Keep links between paragraphs

If a story lists destinations or compares them in a table, use `prose --markdown` to keep the links in place. For example, save this fragment as `piers.html` and run `./spider prose piers.html --markdown`.

```html
<article>
  <p>
    We measured each crossing in the morning before the first tour boat arrived.
  </p>
  <ul>
    <li><a href="/east">East Pier</a></li>
    <li><a href="/west">West Pier</a></li>
    <li><a href="/old">Old Wharf</a></li>
  </ul>
  <p>
    At sunset we repeated the survey using the same equipment and the same crew.
  </p>
</article>
```

Expect three bullets between the paragraphs, starting with `- [East Pier](/east)`. Plain `prose` prints the three names on separate lines. Moving the list after the final paragraph or wrapping it in a related stories panel can cause Spider to skip it.

To distinguish these blocks from menus, Spider checks for a visible `p` immediately before and after the block. All three must be direct children of an `article`, `main` or marked story body such as `<section itemprop="articleBody">`. Each paragraph needs at least 10 unlinked words and at least four unlinked words per linked word.

- A list of links needs 3 to 12 items, each containing one link with a label of 2 to 12 words.
- A table with linked row headings can qualify with 3 to 16 columns and 3 to 16 data rows. Each data row starts with a `th` containing one link with a label of 1 to 12 words. The column headings and remaining cells must be populated and unlinked. The data rows need at least as many unlinked words or numbers as linked words.

Both checks require distinct labels and destinations. Fragment-only links such as `#east`, menu markers and interactive controls rule out this placement check.

### Read a numbered source listing

Some file viewers put each line in a separate table row with a link to the line number. For plain source, use `./spider prose file.html`. Use `./spider prose file.html --markdown` to keep the listing inside a fenced code block.

Spider looks for a `table.code` with a `th.lineno` column, a blank second heading and consecutive linked labels starting at `L1`. It omits the line links and keeps empty rows. Source cells can contain plain text or up to eight nested `span` elements with recognized syntax classes such as `kw` or `token keyword`. Tabs and spaces between these spans stay in the source, including spaces on a blank line. An empty heading may contain a nonbreaking space. Other markup, an unknown class, a partial file starting at a later line or a short fragment can fall back to ordinary text selection. When exact whitespace matters, compare with the original file.

### Process multiple stories

Pass one JSON string per line and end the final line with a newline. Add `--include-title` once to check each page for its own heading.

```sh
printf '%s\n' \
  '"<article><h1>East pier</h1><p>The ferry now leaves from the end of the pier.</p></article>"' \
  '"<article><h1>West pier</h1></article>"' | ./spider batch prose --include-title
```

Expect two replies and exit code `1` because the second input has only a heading.

```jsonl
{"ok":true,"text":"East pier\nThe ferry now leaves from the end of the pier."}
{"ok":false,"text":""}
```

With `batch prose --include-title --markdown`, the first reply's `markdown` string starts with `# East pier\n\n`. Omit `--include-title` for just the body in either format. Add `--large-file` for HTML over 2 MiB if the [encoded line fits in 4 MiB](pages/api.md#process-saved-pages-in-a-batch).

In Blood, `spider.prose_text(html)?` and `spider.prose_markdown(html)?` return the body without adding a title. Neither function fetches resources.

### Reduce worker memory on Linux

If a long-running worker retains too much memory between pages, try this command on Linux with a dynamically linked glibc build. Run it from the repository root.

```sh
python3 -c 'import json, pathlib; print(json.dumps(pathlib.Path("examples/article.html").read_text()))' |
  GLIBC_TUNABLES=glibc.malloc.mmap_threshold=524288:glibc.malloc.trim_threshold=524288 \
  ./spider batch prose --markdown --large-file
```

Check for `"ok":true` and a `markdown` field. The setting applies only to this process. Omit the `GLIBC_TUNABLES` line to restore the default.

On [388 saved pages](https://github.com/mstuart/blood-spider/blob/v0.66.0/benchmarks/regions/READERS66.md#reduce-retained-memory-on-linux), median retained worker memory fell from 28.1 to 9.8 MiB. Median paired time rose 11%. These thresholds do not cap memory. Check throughput and peak use on your own workload before applying them to a service.

## Convert a page to Markdown

```sh
./spider markdown examples/original.html
```

### Read a page with tables and unrelated links

Try the experimental `--focus` reader when a menu or recommendation list sits inside the content you want. It uses the surrounding markup, position and links to select text. No model download or API key is needed.

```sh
./spider markdown examples/harbor-guide.html --focus
```

Look for `Botanical garden` and `North Pier` in the same row. The `More trips` section should be absent. Check the [same page with three readers](../examples/README.md#compare-readers-on-the-same-page) before choosing one for an archive.

For long tables or pages with short labels, confirm the first and last rows against the source. The reader can miss a label or keep a heading that belongs to a different section. Use [a selector](pages/guide.md) when a particular cell matters. See [how to choose a Markdown reader](pages/api.md#choose-a-markdown-reader) for fallback behavior.

### Keep the main content

Use `--main` when you need the story or reference material without the site menu, sidebars and footer. For example, this page contains a link in the main section and a catalog menu.

```sh
printf '%s\n' '<nav>Catalog</nav><main><h1>Sunday service</h1><p>Take the <a href="/lines/n">north line</a>.</p></main>' > service.html
./spider markdown service.html --main
```

Expect this Markdown.

```md
# Sunday service

Take the [north line](/lines/n).
```

Spider first removes common navigation and controls. It favors a main region, article or content wrapper that holds more than half the remaining text by weight. It counts linked text at one fifth the weight of other text. If no region qualifies, it converts the remaining page. Inspect a sample before processing an archive. An aside can contain useful information, and a page can have several stories.

Use `spider.main_markdown(html)?` in Blood or `spider batch markdown --main` for one JSON string per line. For a saved file over 2 MiB, add `--large-file`. The single-page command accepts a regular UTF-8 file up to 4 MiB. In a batch, the entire JSON string must fit in that space. The DOM, nesting and output limits still apply.

With `--main`, Spider can flatten redundant formatting in documents deeper than 96 levels. It removes redundant inline wrappers, including `span`, `font` and unfamiliar inline tags, and layout-only `div` and `section` elements while keeping their children. It keeps one instance of each bold, italic and strikethrough style in a run of repeated emphasis. The writer still rejects content that needs more than 96 levels after this step. The full conversion keeps its original limit.

To keep the whole page, omit `--main`. The main filter can drop a narrow side column when it follows substantial prose and most of its text is linked. It also checks for a related-product grid after a title and description inside a marked-up product. Both checks require at least eight links. Tables, figures, numbered lists and labeled bibliographies protect content from this filter.

If filtering leaves no text, Spider checks whether a misplaced navigation role enclosed a single `main` element. It can also recover a headed lesson from one substantial `aside` inside the content. A forum thread can be the entire document even if its container is labeled `comments`. Embedded comments, ordinary sidebars and hidden elements remain subject to filtering.

For pages with unrelated links, compare `markdown` and `markdown --main`. The latter can remove groups of linked previews after a story, along with link-heavy menus and footers when prose survives elsewhere. A directory or bibliography can look similar. Check representative links and headings before processing the entire site.

On a lesson page, `--main` can omit a panel of links to other lessons. It looks for at least 24 button links in two or more groups after prose. A list, an explanatory paragraph or a link to a section on the same page rules out this check. If your reading list uses groups of buttons, compare the output with `spider markdown INPUT` before indexing it.

The main filter can retain a long directory when a numbered series or several titled groups account for most of the page. It still ignores navigation menus. Use the full conversion to keep unrelated lists, tiny scrolling strips or fixed boxes placed far outside the viewport.

A page can put the only story in a side column. When the other columns contain links or a form, Spider checks for a single eligible `aside` with a title and substantial paragraphs. It leaves competing side columns out.

Some reference pages keep table entries in labeled dialogs. The main reader can keep a long table with headings, a document in a table cell, or a code example that accounts for at least a quarter of the remaining unlinked text. It skips explicit modals and dialogs with forms or links. It also skips standalone code samples that contain HTML links and offer several actions, such as copying and sharing a widget. Omit `--main` if you need those snippets. Check a few examples before using the output as a reference manual.

### Preserve the full document

The library equivalent is `spider.markdown(html)?`. It formats headings, paragraphs, emphasis, blockquotes, lists, inline code and fenced code blocks. It writes image alt text. Links retain relative references, HTTP(S) or mailto destinations. Unsupported schemes and protocol-relative links keep their visible labels. Head content, scripts, styles, templates, noscript elements and elements carrying the HTML `hidden` attribute are omitted. The converter works on the parsed DOM without evaluating CSS layout. It limits nesting to 96 levels and output content to 4 MiB.

Spider escapes ordered list markers in ordinary text so a Markdown reader displays `2025. Field notes` as a paragraph. The Markdown source reads `2025\. Field notes`. HTML ordered lists still use numbered markers. Spider also escapes placeholders such as `---` so Markdown readers keep them as text.

On pages with many links, `--main` can use an explicit article body such as `itemprop="articleBody"` to separate one short story from surrounding menus. It looks for the heading and nearby closing paragraphs or figures. Check the full conversion when a page wraps several stories or adds separate commentary.

Inline code preserves spaces at both ends and converts each line break to a space. Use `<pre>` for code blocks that need to keep their line breaks.

Use `<pre><code class="language-python">print(1)</code></pre>` to get a fenced block labeled `python`. Spider reads `language-` and `lang-` classes on `pre` and on a `code` element that contains the whole sample. A label starts with an ASCII letter or digit and can include `_`, `-`, `.`, `+` and `#`. The limit is 32 characters. Invalid or conflicting labels leave the fence unlabeled. Treat labels from a page as untrusted. Only enable highlighters or diagram renderers you approve.

Spider escapes literal parentheses in link destinations. The Markdown `[Help](/help\(new\))` points to `/help(new)`. A link to `/help%28new%29` stays encoded. A server can route these paths differently.

Spider keeps nonempty link titles and collapses whitespace in them. For example, `<a href="/guide" title="Field manual">Guide</a>` becomes `[Guide](/guide "Field manual")`. If Spider drops the destination, it also drops the title.

Spider preserves word boundaries across inline elements. For example, `Save<strong> 25% </strong>today` becomes `Save **25%** today`. Adjacent spans without spaces, such as `<span>co</span><span>operate</span>`, stay joined.

Spider converts rectangular HTML tables to GitHub Flavored Markdown. It puts the caption above the table and uses the first visible row as the header if it belongs to `thead` or contains only `th` cells. Otherwise, Spider inserts a blank header so the first data row stays in the body.

For example, a row with the product name `A|B` and an empty price cell keeps both columns.

```markdown
| Product | Price |
| ------- | ----- |
| A\|B    |       |
```

Spider replaces line breaks inside cells with spaces and leaves hidden cells blank. If rows have different widths or the table contains `rowspan`, `colspan`, a nested table, or a `pre` block, Spider writes the visible content as prose. Use a [query plan](#choose-values) to extract individual values from those tables.

## Repair common HTML omissions in saved pages

Add `--repair-html` when an export repeats an attribute or leaves out closing tags. For example, the following list has two items and the first item has two IDs.

```sh
printf '%s\n' '<ul><li id="oak" id="old">Oak<li id="pine">Pine</ul>' > trees.html
./spider extract trees.html --css li --values --repair-html
./spider extract trees.html --xpath '//li/@id' --values --repair-html
```

The first command that reads the file returns `["Oak","Pine"]`. The second returns `["oak","pine"]`. Without the flag, Spider keeps its usual parsing rules and returns `["Oak Pine","Pine"]` and `["old","pine"]`.

### Match spaces and line breaks

With full repair, Spider converts literal CRLF and CR line endings to LF before decoding HTML character references. A written `&#13;` still produces a carriage return. Spider can also recover the spaces in an explicitly closed element whose only child is blank text.

```sh
printf '%s\n' '"<p id=a>   </p><p id=b> </p>"' | ./spider batch xpath "//p[text()='   ']/@id" --repair-html
```

Expect `{"ok":true,"values":["a"]}`. Use `normalize-space(.)=''` to match both paragraphs. Blank text mixed with tags or comments, an omitted closing tag, or an opening tag Spider can't verify can still lose spacing. Exact XPath tests use the parsed text. The text Spider displays for an element can still have its whitespace trimmed. [Compare the selectors with lxml](../benchmarks/xpath_spacing/README.md).

### Separate a paragraph from the next block

An HTML paragraph can end without a closing `</p>`. If a price includes the next block, check the paragraph and its following sibling together.

```sh
printf '%s\n' '<!doctype html><article><p id="price">29<div id="was">49</div><p>Shipping</article>' > offer.html
./spider extract offer.html --css '#price' --values --repair-html
./spider extract offer.html --xpath '//article/div/@id' --values --repair-html
```

Expect `["29"]` and `["was"]`. Spider closes a paragraph before a direct child such as `div`, `section` or `table` that can [end the paragraph in HTML](https://html.spec.whatwg.org/multipage/syntax.html#optional-tags). Inline text such as `<strong>29</strong>` stays in the paragraph.

The same flag works on query plans and batches of JSON strings. In a query plan, repair runs before `remove` and before any selection. In batch mode, put the flag after the selector.

```sh
printf '%s\n' '{"steps":[{"css":"ul > li"}]}' > trees.json
./spider query trees.html --query trees.json --repair-html
printf '%s\n' '"<ul><li>Oak<li>Pine</ul>"' | ./spider batch css li --repair-html
printf '%s\n' '"<ul><li>Oak<li>Pine</ul>"' | ./spider batch xpath '//li' --repair-html
```

An exported dropdown can start a second group without closing the first group or its last option. To read the group labels in order, select direct children of `select`.

```sh
printf '%s\n' '<select><option>All<optgroup label=A><option>Oak<option>Pine<optgroup label=B><option>Ash</select>' > choices.html
./spider extract choices.html --css 'select > optgroup::attr(label)' --values --repair-html
./spider extract choices.html --xpath '//select/optgroup/@label' --values --repair-html
```

Both queries return `["A","B"]`. Use `select > option` to read just the ungrouped choice, `All`. Use `option` for all four choices.

In an exported price table, a missing closing tag can make the last price include a footer total. Select the body rows to keep the total separate.

```sh
printf '%s\n' '<table><thead><tr><th>Code<th>Cost<tbody><tr><td>Oak<td>10<tr><td>Pine<td>20<tfoot><tr><td>Total<td>30</table>' > prices.html
./spider extract prices.html --css 'table > tbody > tr > td:nth-child(2)' --values --repair-html
./spider extract prices.html --xpath '//table/tbody/tr/td[2]' --values --repair-html
```

Both selectors return `["10","20"]`. A new `tbody` or `tfoot` can close the previous `thead` or `tbody` in the same table, including its last row and cell. If the HTML omits the opening `tbody` too, select the rows that are direct children of `table`.

### Keep a footer total out of the last price

The following table has two prices and a footer total. The last price cell stays open until the footer starts.

```sh
printf '%s\n' '<table><tr><td>Oak<td><b>10</b><tr><td>Pine<td><b>20</b><tfoot><tr><td>Total<td><b>30</b></table>' > direct.html
./spider extract direct.html --css 'table > tr > td:nth-child(2) b' --values --repair-html
./spider extract direct.html --xpath '(//table/tr/td[2]//b)[last()]' --values --repair-html
./spider extract direct.html --xpath '//table/tfoot/tr/td[2]' --values --repair-html
```

Expect `["10","20"]` for the prices, `["20"]` for the last price and `["30"]` for the total. The repair closes the open row when `tfoot` or `tbody` begins. A browser can insert a `tbody` around the direct rows. Check the tree before reusing a saved-page selector in a browser plan.

### Keep example links out of search results

A form can show an HTML snippet in a text box. Without repair, the link in the snippet can appear alongside the real link.

```sh
printf '%s\n' '<textarea><a href="/sample">Tea &amp; coffee</a></textarea><a href="/order">Buy</a>' > sample.html
./spider extract sample.html --css 'a::attr(href)' --values --repair-html
./spider extract sample.html --xpath '//textarea' --values --repair-html
```

The first command returns only `["/order"]`. The second reads the snippet as text, including the literal `<a>` markup. Spider decodes `&amp;` once in `textarea` and `title`. Inside `iframe`, `xmp`, `noembed` and `noframes` it keeps the original entity spelling. This reads the saved body of an iframe without fetching its source.

A matching end tag ends the text. Without one, the rest of the file belongs to that element. The repair skips SVG subtrees. For browser parsing or content loaded by scripts, [capture a page](browser.md).

### Check the repair limits

This mode keeps the first occurrence of a repeated attribute. It separates directly nested list items, definition terms and descriptions, paragraphs, options, table rows and cells when they share the expected container. For example, `<ul><li><p>Oak<li><p>Pine</ul>` produces two items even though both the paragraph and the item omit their closing tags. Explicitly nested lists and tables stay nested. The repair covers these local patterns only. It does not insert implicit elements such as `tbody` or implement the full HTML5 parsing algorithm.

Use the flag with saved-file `query`, direct CSS or native XPath `extract`, and `batch css` or `batch xpath`. URLs, renderers, schemas and saved baselines cannot be combined with this flag. Existing recordings retain the parsing rules used by `record` and `replay`. The 2 MiB HTML and 100,000 descendant limits still apply.

In Blood, `spider.Document.parse_compatible(html)?` enables all these repairs. Use `parse_compatible(html, .Attributes)` for the first attribute only or `parse_compatible(html, .EndTags)` for omitted closing tags only.

## Keep working alternatives in a selector

Use `article:is(.post, .story)` to select either kind of article. If one alternative uses a pseudo-class the native reader rejects, `:is()` and `:where()` can still match the others. For example, `article:where(.post, :unknown)` matches the same articles as `article.post`. If every alternative is invalid, the list matches nothing. Check the number of results when a missing match could go unnoticed.

An invalid selector in a top-level list, `:not()` or `:has()` can still fail the query. Close brackets, quotes and parentheses before you rely on this behavior. See the [Chromium comparison](https://github.com/mstuart/blood-spider/blob/main/benchmarks/css_selectors/#alternatives-in-is-and-where).

## Select a parent with a specific child path

Use `:has()` to return an article ID when a list directly inside that article contains a tagged item.

```sh
page='"<article id=a><ul><li class=tag>A</li></ul></article><article id=b><div><ul><li class=tag>B</li></ul></div></article>"'
printf '%s\n' "$page" | ./spider batch css 'article:has(> ul > li.tag)::attr(id)'
```

The values are `["a"]`. The `div` in the second article puts its list one level deeper. Use `article:has(ul > li.tag)::attr(id)` to get `["a","b"]`. You can also follow siblings inside `:has()`. For example, `article:has(> ul > li.tag + li)` requires another list item immediately after the tagged one.

## Match empty elements

Native CSS `:empty` follows Chromium's treatment of whitespace. An element with only comments matches. Any text, including a space, tab or line break, prevents a match. A child element also prevents a match.

```sh
printf '%s\n' '"<i id=blank></i><i id=gap> </i><i id=note><!--ok--></i>"' | ./spider batch css 'i:empty::attr(id)'
```

The values are `["blank","note"]`. The same rule applies inside `:not()`, `:has()` and sibling selectors, including crawl link selection. This can change previous query results on whitespace-only elements. Attribute strings and escaped class names such as `.state\:empty` remain literal. The 512-byte limit applies to the selector you supply, including any projection.

## Match optional buttons

`button:optional` matches HTML buttons, including disabled buttons and buttons with a literal `required` attribute. HTML does not make a button mandatory when you add that attribute. Use `button[required]` to inspect the attribute itself. To select optional inputs without buttons, use `input:optional`.

## Match indeterminate controls in saved HTML

Use `:indeterminate` to find radio buttons in groups with no selection and progress bars without a `value` attribute.

```sh
page='"<input id=all type=checkbox indeterminate><progress id=upload></progress>"'
printf '%s\n' "$page" | ./spider batch css ':indeterminate::attr(id)'
printf '%s\n' "$page" | ./spider batch css '[indeterminate]::attr(id)'
```

The first query returns `["upload"]`. A checkbox gets its mixed state from the JavaScript property `input.indeterminate`. Saved HTML cannot preserve that property. If you used `:indeterminate` to find checkboxes with the literal attribute, switch to `[indeterminate]`. The second query returns `["all"]` even if the attribute reads `indeterminate="false"`.

## Preserve class separators in saved HTML

With `--repair-html`, native CSS treats only spaces, tabs, line breaks, carriage returns and form feeds as class separators. A nonbreaking space belongs to the class name. Exact class comparisons in CSS and XPath also preserve repeated spaces.

```sh
printf '%s\n' '"<a id=two class=\"nav  item\"></a><a id=one class=\"nav&nbsp;item\"></a>"' | ./spider batch css '.nav::attr(id)' --repair-html
```

The result contains only `two`. The selector `[class="nav  item"]` matches the same element. Without the flag, Spider normalizes both values to `nav item`. In Blood, preserving class separators is part of the first-attribute option in `Document.parse_compatible`. Attribute projections continue to trim outer whitespace.

## Match tokens in other list attributes

Use `--repair-html` when a separator matters in `rel`, table cell `headers` or an output's `for` attribute. A link marked `external&nbsp;nofollow` has a single token. A link marked `external nofollow` has two.

```sh
printf '%s\n' '"<a id=one rel=\"external&nbsp;nofollow\"></a><a id=two rel=\"external nofollow\"></a>"' | ./spider batch css 'a[rel~=nofollow]::attr(id)' --repair-html
```

Only `two` matches. Plain CSS and XPath equality checks also preserve the original separators in this mode. Literal line endings normalize to line feeds before character references are decoded. Attribute projections still trim outer whitespace.

The same rule applies to list attributes the parser recognizes, including `accesskey`, `dropzone`, `rev`, `accept-charset`, `archive`, `sizes` and `sandbox`. It leaves scalar attributes such as a label's `for` alone. Default parsing and the `.EndTags` option in Blood keep their existing normalization. Each start tag allows up to 128 repairs, including ambiguous character references.
