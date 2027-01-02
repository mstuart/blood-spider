# Blood Spider examples

Choose a task and run it on the saved HTML. The commands work offline.

- [Export a paginated catalog](#export-a-paginated-catalog) with full titles, prices and absolute links.
- [Catch a crossed-out price](#catch-a-crossed-out-price) when a selector still matches.
- [Compare three readers](#compare-readers-on-the-same-page) on a guide with a table and links.
- [Check which places a story mentions](#check-a-list-against-the-story) before reporting a finding.
- [Separate an announcement from replies](#separate-an-announcement-from-replies) before quoting a time.
- [Find the right library fee](#find-the-right-library-fee) when linked cards contain several prices.
- [Choose articles to review](#choose-articles-to-review) when you can only inspect a few files.
- [Reuse a worker](#read-several-pages-with-one-worker) across a batch of files.

To collect images from a live site, use the [photo helper](https://github.com/mstuart/blood-spider/blob/main/docs/agents.md#save-plant-photos-from-a-site). It visits a site you have permission to crawl and saves matching images with their source URLs.

## Set up the CLI

Run the commands from the directory that contains `examples/`. If you use npm, PyPI, Homebrew or Scoop, [install the CLI](https://github.com/mstuart/blood-spider/blob/main/docs/pages/start.md) and use `spider` in place of `./spider`.

- If you downloaded the native CLI archive, it already contains the sample files. Extract it and open the folder that contains the executable.
- If you downloaded just the examples ZIP, unzip it and get the CLI for your platform from [GitHub Releases](https://github.com/mstuart/blood-spider/releases). Place the executable beside the `examples/` directory.
- For the unreleased reader, [build the CLI](https://github.com/mstuart/blood-spider/blob/main/docs/pages/start.md#build-the-cli) in the same checkout as the examples. Use this build for the bookshop, library, Friday ferry, saved shoreline guide, and article review examples.

In PowerShell, replace `./spider` with `.\spider.exe`. Run `./spider --version` to check your setup. The release and the experimental build both report `spider 0.70.0`.

## Export a paginated catalog

Save three books from two listings in one CSV. Use the **unreleased build** and Python 3 to serve the example locally. The published 0.70.0 CLI doesn't support the `absolute_url` field yet.

Start the bookshop in one terminal. Leave it running while you crawl the catalog.

```sh
python3 -m http.server 8765 --bind 127.0.0.1 --directory examples/bookshop
```

In a second terminal at the project root, run the crawl. Choose a new output name if you already have a `books.csv`.

```sh
./spider crawl http://127.0.0.1:8765/ \
  --follow 'li.next a' --depth 1 --limit 2 \
  --schema examples/bookshop/books.json --format csv --output books.csv
```

Open `books.csv`. Expect three rows with `_status` set to `ok`. Here are the three fields from [books.json](bookshop/books.json).

| Title | Price | Link |
| --- | --- | --- |
| Field Notes from the Estuary | £18.50 | `http://127.0.0.1:8765/catalogue/estuary.html` |
| Reading Lights | £9.75 | `http://127.0.0.1:8765/catalogue/lights.html` |
| Tides, Second Edition | £12.00 | `http://127.0.0.1:8765/catalogue/tides.html?edition=2` |

Check `_source` on the third row. It ends in `/catalogue/page-2.html`, so Spider resolves `tides.html` inside `/catalogue/`. The query stays in the link. The first row's `#cover` fragment drops out. Each `_key` is the resolved link. Stop the server with Ctrl+C.

### Adapt the crawl to another catalog

1. Inspect an authorized listing with `./spider fetch URL`. Find the repeated card, its title link, the price and the next-page link.
2. Change `rows` and the field selectors in a copy of the schema. In this example, the visible titles end in an ellipsis. The `title` attribute contains the full name. The `witness` checks that the preview link leads to the same book. Remove it if the site has no second link.
3. Set `--follow` to the next-page selector. Only that link gets followed. Start with two pages and inspect both sources before raising the limits.

A missing or duplicate key stops extraction. If the preview and title disagree, inspect the field checks in JSON before using the row. For more options, run `./spider crawl --help`.

## Catch a crossed-out price

### 1. Try the same selector on two pages

```sh
./spider extract examples/original.html --css .price --values
./spider extract examples/changed.html --css .price --values
```

Both commands exit with code `0`. The first prints `["29.00"]` and the second prints `["49.00"]`. In [changed.html](changed.html), the store now uses `.price` for the old price.

```html
<s class="price">49.00</s><strong itemprop="price">29.00</strong>
```

### 2. Check the price with a second selector

The [product schema](product.json) uses `[itemprop=price]` as a *witness*, a second selector that should find the same price. The [saved baseline](regression.json) includes that schema, the original HTML, and the expected values. Replay it to verify the original page.

```sh
./spider test examples/regression.json
```

Expect `{"ok":true,"changes":[]}`. Now check the redesigned page against the same baseline. This command intentionally exits with code `1`.

```sh
./spider extract examples/changed.html --baseline examples/regression.json
```

Find the entry named `price` in the row's `checks` array. Its status is `conflict`. The selector found `"49.00"` in `value`, and the witness found `"29.00"` in `witness_value`. Spider sets `ok` to `false` and `data.price` to `null`. Skip this row when importing prices.

### 3. Check what happens when the class disappears

In [moved.html](moved.html), only the witness still matches. This command also exits with code `1`.

```sh
./spider extract examples/moved.html --baseline examples/regression.json
```

The price check now reports `candidate`. Review the proposed value of `"29.00"` against the page before changing your selector. The exported `data.price` stays `null`.

## Find the right library fee

Use the [experimental reader built from this checkout](#set-up-the-cli) for both examples.

**How much does it cost to replace a lost library card?** The [announcement](articles/library-news.html) includes three linked previews between the opening and closing paragraphs.

```sh
./spider article examples/articles/library-news.html --text
```

The two paragraphs say the card is **free from Monday**. The reader skips the preview about printing. If you want to check the unrelated prices, run the same file through `./spider markdown examples/articles/library-news.html`.

**How much does it cost to print in color?** On the [services page](articles/library-services.html), the prices and booking instructions are inside links. Keep the descriptions with their destinations.

```sh
./spider markdown examples/articles/library-services.html --focus
```

Check the first link in the output.

```md
[Print a document Color printing costs 20 cents a page at the public computers.](/printing)
```

Each service gets its own line. The five-dollar charge belongs to `/bags`. The room link gives a booking window and no price. [Check the price against a single link](../docs/agents.md#keep-a-price-with-its-service) before an agent uses it.

**How wide is the library's display stand?** [Check a measurement against its label](../docs/agents.md#check-a-measurement-against-its-label) before you answer. All three dimensions use the same unit.

## Choose articles to review

If you have time to check two of three saved pages, start with the files where the article and prose readers disagree most about the length of the story. Run the [review script](review_articles.py) with Python 3.10 or later and the CLI from the same checkout.

```sh
python3 -IBS examples/review_articles.py --budget 2 \
  examples/article.html examples/harbor-guide.html examples/responsive.html
```

The script prints one JSON object per selected file. It reads every input, even when the budget is smaller than the number of files. Set `SPIDER_BIN` if your executable is elsewhere.

| Check first | Article words | Prose words | What to inspect |
| --- | ---: | ---: | --- |
| `responsive.html` | 66 | 89 | Check whether instructions appear twice in the desktop and mobile layouts. |
| `harbor-guide.html` | 68 | 59 | Check the boarding points in the table. |

The third file has 23 words in each result. Equal counts can hide different text. To inspect the first file, compare both answers with the [saved page](responsive.html).

```sh
./spider article examples/responsive.html --text
./spider prose examples/responsive.html
```

The `gap` field divides the difference in word counts by the larger count. Errors come first, then files where neither reader found words. Both cases have a null gap. Other files follow in descending order of gap. Ties keep input order. The script leaves both answers unchanged.

Use local UTF-8 HTML files up to 2 MiB each. The encoded JSON line must fit in 4 MiB. The command exits with `2` for any error, `1` if a reader found no words and there were no errors, or `0` otherwise. It warns on stderr about incomplete results beyond the budget.

For a folder of saved pages, add `--persistent` to reuse one worker per reader. Run this from a source checkout with the matching [Python client](../bindings/python/). The default command works with the CLI alone.

```sh
python3 -IBS examples/review_articles.py --persistent --budget 8 examples/*.html
```

The sample folder includes pages with no article. Expect exit code `1`. Increase the budget to see every incomplete result. Both modes keep at most eight ranked records for this command.

## Separate an announcement from replies

When does the last ferry leave on Friday? The [notice](friday-ferry.html) mentions two times and two piers. Use the CLI built from the same checkout as this example.

```sh
./spider article examples/friday-ferry.html
./spider markdown examples/friday-ferry.html --focus
```

Both results include **20:15 at South Pier**. The article JSON names Mina Vale and keeps two paragraphs. Focused Markdown also includes her biography. East Pier appears in that biography because she covered a trial there last summer.

Check where each statement comes from.

```sh
./spider extract examples/friday-ferry.html --css '#article-body p' --values
./spider extract examples/friday-ferry.html --css '.comments li' --values
./spider extract examples/friday-ferry.html --css '[itemprop=description]' --values
```

The selectors return two announcement paragraphs, three replies and one biography. A passenger asks for a **21:00** sailing in the first reply. The operator hasn't announced that time. To read the whole exchange in context, run `./spider markdown examples/friday-ferry.html` without flags.

Keep each quote with its selector when you send the results to an agent. Only the announcement supports a claim about the schedule. [Compare the readers](../benchmarks/wcxb/boundaries/) on saved articles and mixed pages.

## Check a list against the story

Which sites had nesting pairs? The [shorebird survey](shore-survey.html) links to three maps. Only two sites had pairs.

```sh
./spider article examples/shore-survey.html --text
```

Spider 0.70 keeps the three place names between the opening paragraph and the finding. It skips the email signup. Read the paragraph after the list before you count.

> The team recorded nesting pairs only at Reed Bank and Low Marsh. At Gull Spit the observers saw a single adult.

To get the map paths, read the links directly from the saved page.

```sh
./spider extract examples/shore-survey.html --css 'article li a' --attr href --values
```

```json
["/maps/reed-bank","/maps/gull-spit","/maps/low-marsh"]
```

These paths are relative. The command reads the attributes without opening any maps.

## Recover a story from saved fragments

Use Spider 0.69 or later. The [marsh update](marsh-update.html) stores the story in separate HTML fragments. Retry the empty body without running JavaScript.

```sh
./spider article examples/marsh-update.html --resolve-streams
```

Expect four blocks and the author `Rowan Reed`. Without the flag the same file returns a title and no body. [See when a retry can help](https://github.com/mstuart/blood-spider/blob/v0.70.0/docs/articles.md#recover-a-story-split-across-saved-html).

To check what changed, run [verify_story.py](verify_story.py) with Python 3.10 or later from the same folder.

```sh
python3 examples/verify_story.py examples/marsh-update.html
```

Expect `status` to be `recovered`. Compare the original empty article with the third paragraph in `retry.excerpt`. For an ordinary story, try `examples/article.html`. Its report has `status` set to `ordinary` and `retry` set to `null`.

### Check a saved page with no scripts

The [shoreline guide](articles/saved-guide.html) has a loading screen and a saved story. Try the experimental reader from this branch.

```sh
python3 examples/verify_story.py examples/articles/saved-guide.html
```

Expect `original.exit` to be `1` and `retry.blocks` to be `4`. Check that the excerpt starts with “Choose a spot” and leaves out the editor’s reminder. Compare the headline in the page metadata with the `h1` in the saved story before you quote it.

## Handle an empty result

Try the same product baseline on a ferry schedule.

```sh
./spider extract examples/collection.html --baseline examples/regression.json
```

This command also exits with `1`, but stdout is empty. Spider reports `no rows matched` on stderr. Check for output before decoding JSON. The [Python example](https://github.com/mstuart/blood-spider/blob/main/docs/agents.md#send-only-checked-data-to-stdout) handles both kinds of failure.

## Try another saved page

| Task | Command | What to look for |
| --- | --- | --- |
| Find products without a schema | `./spider discover examples/discover.html` | Field Notes and Pocket Map. Only Field Notes has a currency code. |
| Read an embedded offer | `./spider jsonld examples/jsonld.html --type Offer` | An offer for `29.00` USD at `/@graph/1/offers`. |
| Read a news story | `./spider article examples/article.html --text` | Two paragraphs about a ferry crossing, without the subscription prompt. |
| Keep short links in a schedule | `./spider collection examples/collection.html --text` | West Pier at 08:30 and North Pier at 09:15. |
| [Import URLs](import/README.md) without crawling them | `./spider seeds examples/import/pages.csv --from csv` | Two URLs ending in `/catalog/a` and `/catalog/b`. |

## Check a product price

Read the [product record](jsonld.html) and check the paragraph that displays the price.

```sh
./spider jsonld examples/jsonld.html --type Product
./spider extract examples/jsonld.html --css 'body > p' --values
```

Find SKU `FN-18` in the first reply. Its offer lists `"price":"29.00"` and `"priceCurrency":"USD"`. The second reply is `["USD 29.00"]`. On another page, choose a selector for the same variant. Leave the price unset if you find conflicting offers.

## Compare readers on the same page

The [harbor guide](harbor-guide.html) contains directions, a boarding table, and links to other trips. Run each command from the directory containing `examples/`.

```sh
./spider markdown examples/harbor-guide.html --main
./spider markdown examples/harbor-guide.html --focus
./spider prose examples/harbor-guide.html --markdown
```

- `markdown --main` keeps the boarding table and the links under `More trips`.
- `markdown --focus` uses an experimental layout model built into the executable. It keeps the directions and both boarding points and drops the trip links.
- `prose --markdown` keeps the directions but skips the table on this page.

Before importing the results, check that the fish market still pairs with West Pier and the botanical garden with North Pier. If a table cell is required, select it directly from the HTML.

Run the same comparison in [Python](../bindings/python/README.md#read-a-mixed-layout), [Node.js](../bindings/javascript/README.md#read-a-mixed-layout), or [Rust](../bindings/rust/README.md#read-a-mixed-layout). Each client reads the guide and an empty page in one session. Expect `Empty Markdown` for the second page. For an agent, [check the destination and pier together](../docs/agents.md#choose-what-to-send-to-the-model).

## Read several pages with one worker

Run the [Python example](focus_batch.py) with Python 3.10 or later. It uses only the standard library and the Spider executable. The command reads both pages in one process and prints one JSON object per file, in order.

```sh
python3 examples/focus_batch.py examples/harbor-guide.html examples/harbor-glossary.html
```

Look for `North Pier` in the first record and `[Tide tables](/tides)` in the second. Each has a `file` field, a `status` of `ok`, and a `markdown` field.

To see how the worker handles a gap, create a page with no visible text. Use a POSIX shell from the same folder.

```sh
sample=$(mktemp -d)
printf '%s\n' '<main hidden>Closed for repairs</main>' > "$sample/closed.html"
python3 examples/focus_batch.py examples/harbor-guide.html "$sample/closed.html" examples/harbor-glossary.html
```

The middle record has `"status": "empty"` and no Markdown. The last record still contains the glossary. The example exits with `1` to flag the incomplete batch. It exits with `0` if all records have content and `2` if the batch cannot finish. Discard partial output after a fatal failure.

The example accepts local UTF-8 files up to 2 MiB each. It sends one JSON string per line to `spider batch markdown --focus`, waits for the reply, then reads the next file. The Python client adds the filename. Set `SPIDER_BIN` if the executable is elsewhere.

## Keep links with their definitions

Which links belong to the definition of `Gangway`? Read the full [harbor glossary](harbor-glossary.html), then try the experimental `--focus` reader.

```sh
./spider markdown examples/harbor-glossary.html
./spider markdown examples/harbor-glossary.html --focus
```

The first command includes the trip menu, from `Station map` to `Lost property`. The second skips the menu and keeps all three definitions. Look for this entry between `Berth` and `Pontoon` in both results.

```markdown
## Gangway

The gangway is the ramp between the pier and the ferry. At low tide the ramp gets steeper.

- [Boarding ramps](/maps/ramps)
- [Tide tables](/tides)
```

The menu uses custom `<harbor-link>` elements in a `<nav>` outside `<main>`. Spider can skip a large menu like this when it finds enough prose in the main content.

Inside `<main>`, each entry has a heading with an ID, a paragraph, and a short list of links. Spider can use that repeated pattern to keep the references with their definitions. If you need the exact paths, [verify the links in the HTML](https://github.com/mstuart/blood-spider/blob/main/docs/agents.md#verify-a-glossary-link).

## Read a timetable with a correction

In the [connection table](connection-table.html), West Pier moved its boarding point from the south entrance to the north entrance. The published cell still contains both names.

```html
<td><s>South entrance</s><span class="current">North entrance</span></td>
```

Read the timetable as Markdown.

```sh
./spider prose examples/connection-table.html --markdown
```

Find the first route. Its line, hours and current entrance stay in one row.

```text
| [West Pier](/west) | Red line | Weekdays until noon | North entrance |
```

For an import, compare the entire cell with the element that marks the current entrance.

```sh
./spider extract examples/connection-table.html --css 'tbody tr:first-child td:last-child' --values
./spider extract examples/connection-table.html --css 'tbody tr:first-child .current' --values
```

The first query returns `["South entrance North entrance"]`. The second returns `["North entrance"]`. Use the second selector for this layout. If you want to detect a future change to the markup, [record a baseline](#catch-a-crossed-out-price).

## Read a mix of stories and tables

If you have a POSIX shell, run [read-mixed.sh](read-mixed.sh) on two saved pages. The script uses `./spider`. Set `SPIDER_BIN` to the path of your executable if you installed it elsewhere.

```sh
sh examples/read-mixed.sh examples/prose.html
sh examples/read-mixed.sh examples/discover-table.html
```

The first command prints the ferry story. The second finds no prose, prints a warning to standard error, and reads the book table with `markdown --main`. Review that broader output for menus, unrelated links, or missing rows before importing it. Check that the table starts with `# Books at the fair` and includes both `WB-02` and `SV-04`. The script only retries exit code `1`. It stops on a missing file or a processing error.

## Read a guide and a service notice

```sh
./spider article examples/pier-walk.html --text
./spider article examples/harbor-notice.html
```

The [walking guide](pier-walk.html) puts a table between sections. Find `West Pier 18 minutes along the river`, then read the detour below it. A red flag adds ten minutes.

The [service notice](harbor-notice.html) returns JSON. Look for three blocks and a departure at `07:15`. Check `text` even if the title is correct. A page can have a title and no readable body.

## Check repeated desktop and mobile instructions

The [bike guide](responsive.html) stores two layouts in one file. Compare the eight source sections with the article body.

```sh
./spider extract examples/responsive.html --css section --values
./spider article examples/responsive.html --text
```

The article prints the ramp and bag instructions once each, followed by the cargo bike reservation rule. The bike pass reminder appears twice because the outbound and return sections have different IDs.

Check the last two paragraphs before using the guide. The desktop layout says to arrive 15 minutes early and the mobile layout says 30 minutes. Spider keeps both versions. Confirm the correct time with the ferry operator.

## Examples that need the source tree

Use the full [source checkout](https://github.com/mstuart/blood-spider) to [capture a JavaScript page](https://github.com/mstuart/blood-spider/blob/main/docs/browser.md#try-it-locally), [run the Python document readers](https://github.com/mstuart/blood-spider/blob/main/docs/documents.md), or [write a crawler in Blood](hooks/README.md). The examples ZIP omits the renderer, Python packages, and project lockfile those guides use.
