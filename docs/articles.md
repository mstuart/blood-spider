# Extract an article

Use `article` when you need the title, author, publication date, and body of one story. Spider reads the saved HTML without executing scripts. It can return a title even when it finds no body.

| What do you need?                               | Command                                                     |
| ----------------------------------------------- | ----------------------------------------------------------- |
| A story and its metadata                        | [`article`](#read-a-saved-page)                             |
| Just the words, including table rows in a guide | [`article --text`](#read-a-guide-with-a-table)              |
| A story with headings and links                 | [`prose --markdown`](query.md#read-the-body-of-a-story)     |
| Directions, links, and a timetable              | [`markdown --focus`](pages/api.md#choose-a-markdown-reader) |
| A list of separate stories                      | [`collection`](collections.md)                              |

## Read a saved page

From the repository root, run these commands against the [sample ferry announcement](../examples/article.html).

```sh
./spider article examples/article.html
./spider article examples/article.html --text
```

The JSON includes a title, the publisher's metadata, the body and the number of text blocks. Empty metadata fields are empty strings.

```json
{
  "title": "Harbor ferry adds an evening crossing",
  "author": "Ada Lane",
  "published": "2026-06-18T09:00:00Z",
  "canonical": "https://example.org/harbor/ferry",
  "text": "The ferry will leave West Pier at 21:30 on Fridays from July.\n\nTickets for the new crossing go on sale on Monday.",
  "blocks": 2
}
```

The second command prints the two paragraphs as plain text. Use `--output story.txt` with `--text` to save them. You can pass an HTTP(S) URL in place of the file. The [network options](pages/api.md#network-and-crawl-options) apply to a fetched page.

## Check a batch before importing it

[Find the right library fee](../examples/README.md#find-the-right-library-fee) on two pages with linked cards. In an article, Spider can omit a grid of thumbnail previews when at least two substantial paragraphs remain. A standalone list keeps its previews. On a service directory, try `markdown --focus` to keep a run of three or more linked headings and descriptions together. Check the surrounding text before using a price. Recommendations can have the same layout as a directory.

[Choose articles to review](../examples/README.md#choose-articles-to-review) with a fixed budget. The example compares word counts from `article` and `prose` on the same saved file. A large gap can point to duplicated text or a missing table. Read the original before choosing either answer.

## Keep the byline separate from the biography

The [Friday ferry notice](../examples/friday-ferry.html) includes a biography below the story. Compare the two outputs.

```sh
./spider article examples/friday-ferry.html
./spider extract examples/friday-ferry.html --css '[itemprop=description]' --values
```

The article names Mina Vale in `author`. Its two paragraphs describe a sailing from South Pier. The second command returns a biography about her reporting at East Pier.

Spider can omit a secondary Schema.org `Person` panel marked as the author when the story has a heading and two substantial paragraphs elsewhere. It looks for a description and an image or profile link in the author’s own scope. A profile that contains another story or a heading can stay in the text. Inspect the source when attribution matters.

### Check a dated byline

In the **unreleased build**, try the [clock story](../benchmarks/local_pages/first_read/story-01.html) from the project root.

```sh
./spider article benchmarks/local_pages/first_read/story-01.html
```

Look for `Jo Tyler` in `author` and `2025-04-23` in `published`. The body begins with “For six weeks”. Spider can read a standalone author link and date immediately after the headline in an opening article header. Existing publisher metadata takes priority. A sentence that mentions a person and a date can still belong to the story.

## Check a list of links

When a paragraph introduces a list and the story continues below it, `article` can keep the link labels as separate blocks. It can also skip an embedded signup form when its controls and surrounding paragraphs identify it as an interruption. Both checks apply automatically in Spider 0.70.

In the **unreleased build**, the list can mix linked and unlinked entries. In [the village survey](../benchmarks/local_pages/layouts/villages-mixed-links.html), all three places belong to one finding. Check the introduction and the sentence after the list before quoting it.

Try the [shorebird survey](../examples/README.md#check-a-list-against-the-story). The linked places tell you where people looked. The next paragraph tells you where they found nesting pairs.

Use `extract` with `--attr href` when you need the destinations. A standalone directory or menu can disappear from the article body. An absent link in the body tells you nothing about the original page.

## Recover a story split across saved HTML

Run `./spider --version` and check for Spider 0.69 or later.

Some sites send a page shell first and append the story in later HTML fragments. The [marsh update](../examples/marsh-update.html) has a title and author in the shell. Its four paragraphs arrive in a separate hidden element.

```sh
./spider article examples/marsh-update.html
```

The first command reports `"blocks":0` and exits with code `1`. Retry the same file with stream resolution enabled.

```sh
./spider article examples/marsh-update.html --resolve-streams --text
```

Look for the volunteers’ bird count in the third paragraph. A separate hidden note stays out of the result. Omit `--text` to check the author and block count.

The flag keeps successful results from the ordinary reader, including its existing handling of detached articles. When the body is empty, check what the saved file contains.

**The file still has placement instructions.** Spider recognizes a limited set of React instructions. It checks the templates, fragment IDs, and placement order, then joins the fragments in a private copy of the page. It never runs JavaScript or fetches more HTML.

If the saved page contains loading boxes, look between the template and its closing marker. In this checkout, the retry accepts up to 16 empty `div` elements in that space, including nested boxes and siblings. The boxes can have a class. Text, a button or an ID in any box stops the retry. For example, a headline placeholder followed by an empty body placeholder can resolve, but a visible **Retry** button means the page needs review.

The headline must agree with the page title. An ambiguous heading, a missing instruction or an unsupported script can leave the body empty.

**The archive removed scripts and comments.** In this checkout, the retry can also read a saved guide if the file has all of these clues.

- A template points to a single saved fragment. The next `main` contains only empty loading boxes, including at least two marked `animate-pulse`.
- The fragment has a matching `main` with the same classes. It contains a single headline followed by a marked article body.
- A `meta` element named `script:ld+json` in the original head declares a Schema.org article. Its headline matches the saved headline exactly. Spider uses that headline for the recovered title.

Try the [shoreline guide](../examples/articles/saved-guide.html) with the experimental build.

```sh
./spider article examples/articles/saved-guide.html --resolve-streams
```

Expect the title “How to photograph a changing shoreline” and four blocks. The editor’s note stays hidden. Without the flag, the title is “Field notes from the harbor” and the body is empty.

Both paths require at least four substantial paragraphs and a common source for the selected text. In a saved guide, a long callout with complete sentences and no links can help identify the body. Four callouts alone won’t recover a guide. Keep the original file for review. A recovered fragment can differ from the page a visitor would see. If the story arrives in a later request, save the rendered page in a browser.

| Input                            | How to opt in                            |
| -------------------------------- | ---------------------------------------- |
| Saved UTF-8 HTML                 | `spider article FILE --resolve-streams`  |
| One JSON string of HTML per line | `spider batch article --resolve-streams` |
| Blood string                     | `spider.stream_article(html)?`           |

In Python, [open an article session](integrations.md#reuse-an-article-worker-in-python) with `resolve_streams=True` to read multiple groups of files.

The CLI accepts a file up to 2 MiB. Add `--large-file` for up to 4 MiB, including the encoded JSON line in batch mode. The flag cannot be combined with a URL or renderer. Crawls and MCP requests use the default reader.

## Read a guide with a table

The [walking guide](../examples/pier-walk.html) uses a separate `<article>` for each section. The second section is a table. Check that you get the route, the walking times, and the boarding instructions in order.

```sh
./spider article examples/pier-walk.html --text
```

Look for `West Pier 18 minutes along the river` between `Find the path` and `Board the ferry`. Spider flattens table rows to text. To use a time in a trip planner, [verify the row](agents.md#verify-a-fact-in-a-guide) before saving it.

Spider can join a guide with a substantial introduction, at least three prose sections, and one table between them. A table of links, a signup form, or a second table can prevent that recovery. Use a [schema](pages/guide.md) when you need named columns.

## Read a newsletter issue

Some sites use the same layout for a published issue and a signup form. Spider looks for a single issue with a visible heading and a substantial body. It can also recognize older pages that frame a story with a fieldset and a legend.

A link or a `<span>` can split a word in the headline. Spider reads `<span>F</span>erry` as “Ferry” when it matches the page title. A space or a line break after the initial prevents that match.

Check the first and last paragraphs against the saved page. If the body is empty, inspect the page with `./spider markdown issue.html`. A short announcement or a body with form controls can fail the article checks. Keep subscription instructions out of your summary.

## Check repeated paragraphs in responsive layouts

Some publishers include both desktop and mobile instructions in the saved HTML. Try the [bike guide](../examples/responsive.html) from the repository root.

```sh
./spider article examples/responsive.html --text
./spider extract examples/responsive.html --css '#check-in' --values
```

The article reader keeps one copy of each matching ramp and bag instruction. It checks adjacent `<section>` elements with the same nonempty ID, a `desktop` class followed by its `mobile` counterpart, and identical inner HTML. This check applies to small sections with simple paragraph markup. The bike pass reminders have different IDs, so both survive.

The two check-in sections share an ID but give different times. The selector returns both instructions in source order. If you need a single value, verify which time is current before importing it.

Spider also checks adjacent `ssr-variant` panels that carry different screen labels. It keeps the first of two matching panels when the contents include multiple paragraphs and the inner HTML matches. Different links or wording keep the panels separate. Inside a story, Spider can skip an Elementor section marked hidden on desktop, tablet, and mobile after it finds prose in the same container. These checks apply to `article`. A CSS selector still sees the original elements.

## Handle a title with no body

```sh
./spider article examples/harbor-notice.html
```

The [notice](../examples/harbor-notice.html) has a section heading above a placeholder that already contains three paragraphs. The title matches the main heading. Spider can recover the single marked article body from that placeholder. Expect `blocks` to be `3` and the text to mention `07:15`.

Check `text` before importing a document. When the reader skips a page, JSON can contain a title with `blocks: 0` and an empty `text`. With `--text`, the same page produces no text and exits with code `1`. Keep that case separate from input errors. Check the saved HTML for the missing paragraph. If the page lists several stories, try the [collection reader](collections.md).

## Read a research paper

When you need the discussion section, first run `./spider prose paper.html --markdown`. Check that the heading and the last paragraph survived. A section named `discussion` can contain either the author's analysis or reader comments. Spider looks for repeated paragraphs with citations inside an article with a bibliography. It still filters ordinary comment panels.

Use `./spider markdown paper.html` to inspect the whole page if you need the reference list. Compare any citation links with the original HTML.

## Check the metadata

Spider reads [embedded JSON-LD](jsonld.md#choose-objects) when exactly one root object or `@graph` member has a supported article type. An object with multiple matching types counts once.

- General articles and blogs include `Article`, `BlogPosting`, and `LiveBlogPosting`.
- Research and technical publications include `ScholarlyArticle`, `MedicalScholarlyArticle`, and `TechArticle`.
- News coverage includes `NewsArticle`, `AnalysisNewsArticle`, `BackgroundNewsArticle`, `OpinionNewsArticle`, `ReportageNewsArticle`, `ReviewNewsArticle`, and `AskPublicNewsArticle`.

Spider skips malformed or external scripts. If the page exceeds a JSON-LD limit or contains several matching articles, Spider uses only the HTML metadata. Spider checks Highwire citation, Dublin Core, and Parse.ly tags in the document head. Each source fills fields left empty by higher-priority sources.

| Field       | Sources in order of preference                                                                                                                                                    |
| ----------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `title`     | Open Graph title, Twitter card title, first visible `h1`, JSON-LD `headline` or `name`, `citation_title`, Dublin Core title, `parsely-title`, document title                      |
| `author`    | First `author` or `byl` meta value, JSON-LD `author`, `citation_author`, Dublin Core creators, `parsely-author`                                                                   |
| `published` | `article:published_time` or `datePublished` meta value, JSON-LD `datePublished`, first `citation_publication_date` or `citation_date`, Dublin Core issue date, `parsely-pub-date` |
| `canonical` | Canonical link, `og:url`, JSON-LD `url`, JSON-LD `mainEntityOfPage` as a string or an object with `@id`, `parsely-link`                                                           |

For Dublin Core, Spider accepts the prefixes `DC.` and `DCTERMS.` regardless of case. It reads `title`, `creator`, and the first `issued` or `date.issued` value. A general `DC.date` or a revision date such as `DCTERMS.modified` leaves `published` empty unless another source supplies a publication date.

Spider uses individual Parse.ly tags when `parsely-type` is absent or set to `post`. Other values, including `sectionpage`, exclude all Parse.ly fields. Spider ignores the combined `parsely-page` tag.

JSON-LD authors can be strings or objects. Spider prefers the publisher's `name`. If a `Person` or an untyped author object has no usable `name`, Spider joins `givenName` and `familyName` in that order with one space. Both parts must be present.

Spider joins names from the first qualifying source with `; ` in source order. It accepts JSON-LD arrays and repeated Highwire, Dublin Core, or Parse.ly author tags. It skips JSON-LD values longer than 2,048 bytes and omits a combined byline over that limit. It leaves date strings in the publisher's format. URLs can be relative or inaccurate and never change which URL Spider fetches.

## Stream a collection

In one terminal, start a local server.

```sh
python3 -m http.server 8765 --bind 127.0.0.1 --directory examples
```

In another terminal, run the crawler.

```sh
./spider crawl http://127.0.0.1:8765/article.html --articles --depth 0 --stream
```

Expect one JSON line with `source` set to the requested URL and `article` set to the record shown above. For an index of stories, increase `--depth` and choose a `--follow` selector that matches the story links. Spider discovers links in the original page even if it skips that page in the article output.

Without `--stream`, the default is a JSON array. Pass `--format jsonl` for a buffered line per record. Use `--articles` on its own, without field selectors or a schema. A stream can contain earlier records if a later request fails. Check the process exit code before marking a job complete.

## Handle missing or noisy results

- Exit `0` means Spider emitted a body. The reader can include extra text or miss a paragraph. Check a sample before importing many articles.
- Exit `1` means no body qualified. A single-page JSON result can still contain metadata. Plain text is empty. A crawl skips those pages and returns `1` if it found no stories at all.
- Exit `2` indicates invalid input, a limit or an operational failure. By default, input must be UTF-8 HTML of at most 2 MiB. Use `article FILE --large-file` to [allow up to 4 MiB for a trusted local file](collections.md#read-larger-saved-pages). Spider accepts at most 100,000 descendants. The reader visits up to 1,024 nested elements and collects up to 20,000 nonempty blocks. It skips excluded subtrees. The error message identifies which limit stopped the reader.

The reader joins inline fragments, scores the amount of prose relative to links, and favors semantic containers. It filters common page furniture such as navigation, cookie banners, sidebars and sharing controls. It can withhold an index with two similarly sized stories. If a group of recommendation cards competes with a longer section of prose outside those cards, the reader can select that separate section. Short announcements, dense lists, quoted posts, captions, tables and pages that depend on JavaScript still need review. To investigate, [inspect the saved page](inspect.md) or use [Chromium](browser.md) to capture the rendered HTML.

### Separate a story from linked previews

A page can show other headlines and summaries inside the story container. The article reader checks for at least three adjacent cards in a marked news list. Each needs a linked title and a short summary. Spider omits these cards only when the selected region contains at least two substantial paragraphs outside the list.

Review a roundup if the introductions carry part of the story. The [news comparison](../benchmarks/daniel/PREVIEWS.md) reports both extra text removed and reference matches lost. To keep every summary, select the list items directly. A page that consists entirely of a list may work better with the [collection reader](collections.md).

### Read an older news layout

An older page can put an entire story inside a heading, a table cell marked as a menu or a single link. If the normal reader returns no body and finds no article element, Spider can check a single candidate against the document title and the amount of prose. Two candidates are ambiguous. A link also needs a matching linked headline and article metadata.

Check the first and last paragraphs against the source before importing recovered text. The [news replay](../benchmarks/daniel/DEVELOPMENT.md) compares every changed article with its reference. On a page with several dated entries, try the [collection reader](collections.md). It can keep several posts in one result.

### Recover an article inside a sharing panel

Some sites put an entire story inside a panel marked `sharing-controls`. When the first pass misses the story, Spider can use an explicit `itemprop="articleBody"` region and a single headline inside the article. The body must contain at least two substantial paragraphs. Spider still skips sharing prompts and unrelated text around that body.

Older HTML can also hide the start of a story inside a malformed conditional for Internet Explorer. Spider retries the article parse only when the parsed declaration in the head contains the beginning of the body and the original markup matches that pattern. The repair leaves the original DOM available for other queries. Filtering a document with `without` disables this retry so removed elements stay out.

[Replay these two cases on saved articles](../benchmarks/unseen/body.md). If your page still has an empty body, inspect the rendered HTML for an explicit article container or [extract a known field with a selector](pages/guide.md).

### Check for missing sections

A short result can be a list of references from a longer article. Check the first and last paragraphs against the source. Spider can now use the surrounding document when the strongest region contains only list items and the page has several long paragraphs and section headings.

Some publishers put the story in the target of a share button or a table of contents. Spider looks for a section heading and at least three substantial paragraphs before including these regions. A guide can also use one `article` per section. Spider checks for an introduction, a single page heading and at least three sections with unlinked headings and prose.

If the page has no visible story, Spider checks two more layouts. An unclosed banner can contain the main story and a footer. A server can also send the story as a hidden fragment for a template placeholder. Spider requires a matching headline, substantial prose and a single strong story. For a fragment, it also verifies two pairs of template and segment IDs. It never runs the scripts that assemble the page.

Review these results if you need only text visible in a browser. A saved fragment can contain text the browser would replace. Use [the browser renderer](browser.md) to read the page after scripts run.

[Check which pages changed](../benchmarks/prospective/DEVELOPMENT.md) after the first comparison. These are development results on previously scored pages.

## Read a table in a story

Some publishers put a data table inside a `figure` element. Inside an `article`, Spider can read one such table directly inside the figure. A two-column timetable with rows for North Pier and West Pier produces text like this.

```text
Stop Time

North Pier 8

West Pier 9
```

The table needs at least two rows and two columns, with the same number of cells in every row. A photograph alongside the table, a nested table, spanning cells or a presentation role can cause Spider to skip the figure. The reader omits the figure caption. Use [a schema](pages/guide.md) if you need a separate value for each cell. See the [measured changes on nine articles](../benchmarks/figures/README.md).

## Use the Blood API

```blood
test "read the main story" {
    let result = spider.article("<article><h1>Harbor</h1><p>The last ferry leaves the pier at 21:30 tonight.</p></article>")?
    assert result.title == "Harbor"
    assert result.blocks == 1 && result.text.contains("21:30")
}
```

`spider.article(html)` returns an `Article` or fails with `ExtractError`. Check `result.text.is_empty()` before inserting a record. The library performs no network requests.

See [the article benchmark](../benchmarks/articles/README.md) for the reference pages, exact scoring rules and held-out results.
