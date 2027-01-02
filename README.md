# ![Blood Spider](docs/public/cover.svg)

**Web scraping with built-in regression tests.** Blood Spider is an open-source CLI and Blood library for extracting structured data and article text. Save a page that works, then check what your scraper returns after a redesign.

[Download the CLI](https://github.com/mstuart/blood-spider/releases/latest) · [Get started](docs/pages/start.md) · [Examples](examples/README.md) · [Docs](docs/README.md) · [API](docs/pages/api.md) · [For agents](docs/agents.md)

A store marks a notebook down to **29.00**. After a redesign, the `.price` selector still matches, but it returns the crossed-out price of **49.00**.

```html
<s class="price">49.00</s><strong itemprop="price">29.00</strong>
```

[Catch the mismatch offline](#catch-a-stale-price) with a second selector before importing the price.

## Try it with npx or uvx

Extract a heading from HTML without a global install. Choose one command for your environment.

**Node.js 20+** · [npm](https://www.npmjs.com/package/blood-spider)

```sh
echo '"<h1>Fern</h1>"' | npx --yes blood-spider batch css h1
```

**Python 3.10+ with [uv](https://docs.astral.sh/uv/)**

```sh
echo '"<h1>Fern</h1>"' | uvx blood-spider batch css h1
```

Expect `{"ok":true,"values":["Fern"]}`. For a shorter command on repeated runs, install `spider` below.

## Install the CLI

**Homebrew** on Apple silicon or Linux x86-64 and ARM64

```sh
brew tap mstuart/spider https://github.com/mstuart/blood-spider
brew install mstuart/spider/blood-spider
```

**Python 3.10+** in a virtual environment · [PyPI](https://pypi.org/project/blood-spider/)

```sh
python -m pip install blood-spider
```

**Windows x86-64** with Scoop

```powershell
scoop install https://raw.githubusercontent.com/mstuart/blood-spider/main/bucket/blood-spider.json
```

**macOS or Linux without Homebrew** · [Review the installer](install.sh)

```sh
curl -fsSL https://raw.githubusercontent.com/mstuart/blood-spider/main/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
```

Try a selector in your terminal. This works offline from any directory, including in PowerShell.

```sh
echo '"<h1>Fern</h1>"' | spider batch css h1
```

Expect `{"ok":true,"values":["Fern"]}`. For upgrades, platform requirements, or the CLI with sample pages, see the [installation guide](docs/pages/start.md#install-the-cli).

## Give an agent a task

> Save the plant photos from this nursery's catalog. Skip logos and portraits. Download each image once and keep the page it came from.

[Try the photo workflow](docs/agents.md#save-plant-photos-from-a-site) with a site you can use. The agent finds the image selector in the HTML. Spider crawls the pages and a [Python helper](examples/photos.py) saves the files and a source manifest. The helper works with the 0.70.0 CLI and ships separately from that release.

> Get the first two pages of books. Save the full titles, prices and links to a CSV. Skip the detail pages.

[Try the bookshop example](examples/README.md#export-a-paginated-catalog) with the **unreleased build**. One crawl reads both listings and resolves each link against the page it came from. The [agent guide](docs/agents.md#export-a-paginated-catalog) shows how to check the result.

## Try it offline

The following examples use saved pages. If you installed the CLI above, [download the examples](https://github.com/mstuart/blood-spider/archive/refs/tags/v0.70.0.zip), open the extracted folder containing `examples/`, and use `spider` in place of `./spider`.

For the CLI and examples together, [download a native archive](https://github.com/mstuart/blood-spider/releases/latest). Verify it against `SHA256SUMS.txt` and extract it. Open the folder containing `spider` and `examples/`. In PowerShell, use `.\spider.exe` in place of `./spider`.

Use the examples packaged with your release. For the unreleased reader, [build the CLI](#build-and-run) from this checkout. Python article sessions also need the [client from this checkout](docs/integrations.md#python). Both the release and this branch report `spider 0.70.0`.

### Catch a stale price

Run the original selector on the [redesigned page](examples/changed.html).

```sh
./spider extract examples/changed.html --css .price --values
```

It prints `["49.00"]` and exits successfully. Now run the same page against a [reviewed baseline](examples/regression.json) that ships with the CLI.

```sh
./spider extract examples/changed.html --baseline examples/regression.json
```

**Expect exit code 1.** The [schema](examples/product.json) checks the price with a second selector, `[itemprop=price]`. Spider reports a `conflict`, keeps both observations in `checks`, and sets `data.price` to `null`. Your importer can stop before it writes the wrong price.

| Try the same check on | `.price` | `[itemprop=price]` | Result | Exit |
| --- | ---: | ---: | --- | ---: |
| [Original page](examples/original.html) | 29.00 | 29.00 | Accept 29.00 | 0 |
| [Redesigned page](examples/changed.html) | 49.00 | 29.00 | Review the conflict | 1 |
| [Missing class](examples/moved.html) | No match | 29.00 | Review the candidate | 1 |

The two selectors can agree on the wrong element. [Choose a second selector](docs/pages/start.md#record-a-baseline) that uses a different clue, then inspect the result on more than one layout.

### Run a regression test

```sh
./spider test examples/regression.json
```

Expect `{"ok":true,"changes":[]}`. This replays the saved HTML. To test a new capture, [add `--against` in CI](docs/pages/start.md#add-the-test-to-ci). To let a price change while checking that the selectors still agree, use `extract --baseline`.

### Read a page

Read a ferry announcement as text or keep the directions and boarding table in the [harbor guide](examples/harbor-guide.html) as Markdown. Neither command needs a schema.

```sh
./spider article examples/article.html --text
./spider markdown examples/harbor-guide.html --focus
```

The second command includes this table.

| Destination | Boarding point |
| --- | --- |
| Fish market | West Pier |
| Botanical garden | North Pier |

Choose [`prose` for a story or `markdown --main` for a broader page](docs/pages/api.md#choose-a-markdown-reader). The experimental `--focus` reader uses a layout model built into the CLI. [Compare all three outputs](examples/README.md#compare-readers-on-the-same-page) before choosing a reader for your pages.

For a table with a correction, [compare the whole cell with its current value](examples/README.md#read-a-timetable-with-a-correction). You can keep the row in Markdown and select its active value for an import.

### Recover a missing article

The [marsh update](examples/marsh-update.html) includes a title and author, but the [story arrives in separate HTML fragments](examples/README.md#recover-a-story-from-saved-fragments). With Spider 0.69 or later, try this offline.

```sh
./spider article examples/marsh-update.html --resolve-streams --text
```

Look for the bird count in the third paragraph. The reader tries the saved fragments only when the first pass finds no body. It runs no JavaScript. [Check the source before answering](docs/agents.md#check-a-saved-article-before-answering).

From a source checkout, [keep a Python reader open](docs/integrations.md#reuse-an-article-worker-in-python) across batches. [Choose which articles to review](examples/README.md#choose-articles-to-review) when the readers disagree.

## What do you want to scrape?

| Task | Where to start |
| --- | --- |
| Read a story or a timetable | [Article text](docs/articles.md) · [Links in a story](examples/README.md#check-a-list-against-the-story) · [Lists and directories](docs/collections.md) |
| Collect products and prices | [Match a price to a service](docs/agents.md#keep-a-price-with-its-service) · [Embedded JSON-LD](docs/jsonld.md) · [Discover records](docs/discover.md) · [Follow detail pages](docs/detail.md) |
| Handle a redesign | [Inspect a conflict](docs/inspect.md) · [Review suggested selectors](docs/adaptive.md) |
| Crawl a site you have permission to access | [Resume a crawl](docs/pages/guide.md#resume-after-interruption) · [Render JavaScript](docs/browser.md) · [Export saved pages](docs/offline.md) |
| Use Spider in an application | [Blood](docs/pages/api.md#blood-library) · [Python, Node.js, and Rust](docs/integrations.md) |
| Connect an agent | [Check a fact in context](docs/agents.md#verify-a-fact-in-a-guide) · [Handle exit codes](docs/agents.md#handle-the-exit-code) · [Offline MCP](docs/pages/guide.md#connect-an-mcp-client) · [Web MCP](docs/webmcp.md) · [llms.txt](docs/llms.txt) |

## Compare readers

[Compare Spider and Trafilatura on your own saved pages](benchmarks/local_pages/). Start with a ticket table and a short announcement, then supply your own expected text.

On 775 saved articles, the [unreleased reader](benchmarks/reader_examples/LAYOUTS.md) returned text on 770. [Retrying empty articles](docs/articles.md#recover-a-story-split-across-saved-html) recovered two more. Trafilatura 2.4.0 returned text on all 775 and led on the 150-article subset.

| WCXB sample | Spider word F1 | Trafilatura word F1 | Spider four-token F1 | Trafilatura four-token F1 |
| --- | ---: | ---: | ---: | ---: |
| 775 articles | 0.9563 | 0.9476 | 0.9449 | 0.9340 |
| Same articles with retry | 0.9589 | 0.9476 | 0.9475 | 0.9340 |
| 150 of those articles | 0.9553 | 0.9681 | 0.9466 | 0.9575 |
| 253 mixed pages | 0.7997 | 0.7833 | 0.7531 | 0.7280 |
| 102 mixed pages | 0.8460 | 0.8133 | 0.8027 | 0.7764 |

Spider’s default reader processed **645 articles/s** and retained **16.0 MiB** per worker. Trafilatura processed **32 articles/s** and retained **51.7 MiB**. We timed warm workers on one Linux CPU. Memory is proportional set size after each pass. The measurements exclude downloads and browser rendering.

These are previously studied pages. On [eight new synthetic examples](benchmarks/local_pages/first_read/), Spider won five, tied two and lost one before we reviewed the misses. We weighted articles equally and gave each mixed site one vote. Spider led on both mixed averages. Trafilatura won more individual mixed pages on word F1. The 95% intervals for both mixed groups include a tie. [Check wins, losses, empty answers and timings](benchmarks/reader_examples/LAYOUTS.md#how-accurate-were-the-readers) or [compare the 0.70 baseline](benchmarks/regions/READERS70.md).

## Build and run

For unreleased examples, use **Code → Download ZIP** on the branch you're reading. Open the checkout containing `package.blood`. With [Blood 0.0.27](https://github.com/anomalyco/blood/releases/tag/v0.0.27), Clang 16 or later, and Git installed, run these commands on Linux x86-64.

```sh
blood pkg fetch
blood build --release --frozen -o spider
./spider test examples/regression.json
```

Expect `{"ok":true,"changes":[]}`. See [Homebrew](docs/homebrew.md) or [Docker](docs/docker.md) for other installation options.

## Which tools does Spider run?

Reading saved HTML with `article`, `markdown`, or CSS selectors works with the native CLI alone. For other tasks, install only the tools you need.

| Task | What Spider starts |
| --- | --- |
| Fetch HTTPS pages, use a cookie jar, or run a request plan | curl 8.4 or later |
| [Reuse HTTPS connections](docs/https.md) with `--https-pool` | The executable you select, normally `spider-pool` built with libcurl |
| [Run full XPath](docs/xpath.md) with `spider xpath` | `python3` with lxml in isolated mode |
| [Render HTML](docs/pages/guide.md#render-inline-javascript) with `--renderer` or run a [browser plan](docs/browser.md) | Node.js with the selected adapter or the bundled browser driver |

Use trusted programs on your `PATH`. Choose helper paths and browser plans yourself. Never take them from scraped pages. See the [security policy](SECURITY.md) for how Spider handles HTTPS, crawl state, and private reports.

## Project

[Contribute](CONTRIBUTING.md) · [Benchmarks](benchmarks/README.md) · [Scrapling comparison](CAPABILITIES.md) · [Release history](HISTORY.md) · [Agent skill](agent-skill/SKILL.md)

[![Blood checks](https://github.com/mstuart/blood-spider/actions/workflows/check.yml/badge.svg?branch=main)](https://github.com/mstuart/blood-spider/actions/workflows/check.yml) [![Latest release](https://img.shields.io/github/v/release/mstuart/blood-spider?color=dc460f&label=release)](https://github.com/mstuart/blood-spider/releases/latest) [![MIT license](https://img.shields.io/badge/license-MIT-282828)](LICENSE)

[MIT](LICENSE) © 2026 mstuart. See [third-party notices](THIRD-PARTY-NOTICES.md).
