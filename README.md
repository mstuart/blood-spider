# ![Blood Spider](docs/public/cover.svg)

**Read articles, extract typed records, and catch broken selectors.** Blood Spider is a web scraper for the command line and Blood applications.

[Get started](docs/pages/start.md) · [Examples](examples/README.md) · [Documentation](docs/README.md) · [API reference](docs/pages/api.md) · [For agents](docs/agents.md) · [Releases](https://github.com/mstuart/blood-spider/releases)

[![Blood checks](https://github.com/mstuart/blood-spider/actions/workflows/check.yml/badge.svg?branch=main)](https://github.com/mstuart/blood-spider/actions/workflows/check.yml) [![Latest release](https://img.shields.io/github/v/release/mstuart/blood-spider?color=dc460f&label=release)](https://github.com/mstuart/blood-spider/releases/latest) [![MIT license](https://img.shields.io/badge/license-MIT-282828)](LICENSE)

## Try it with npx or uvx

Read a heading from a line of HTML. Pick one command. Each downloads the CLI from the [0.70.0 release](https://github.com/mstuart/blood-spider/releases/tag/v0.70.0) and runs it without a global install.

**Node.js 20+**

```sh
echo '"<h1>Fern</h1>"' | npx --yes https://github.com/mstuart/blood-spider/releases/download/v0.70.0/blood-spider-cli-0.70.0.tgz batch css h1
```

**Python 3.10+ with uv**

```sh
echo '"<h1>Fern</h1>"' | uvx --no-index --find-links https://github.com/mstuart/blood-spider/releases/expanded_assets/v0.70.0 blood-spider batch css h1
```

Expect `{"ok":true,"values":["Fern"]}`. For a shorter command on repeated runs, install `spider` below.

## Install the CLI

**Homebrew** on Apple silicon or Linux x86-64 and ARM64

```sh
brew tap mstuart/spider https://github.com/mstuart/blood-spider
brew install mstuart/spider/blood-spider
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

## Try it offline

The following examples use saved pages. If you installed the CLI above, [download the examples](https://github.com/mstuart/blood-spider/archive/refs/tags/v0.70.0.zip), open the extracted folder containing `examples/`, and use `spider` in place of `./spider`.

For the CLI and examples together, [download a native archive](https://github.com/mstuart/blood-spider/releases/latest). Verify it against `SHA256SUMS.txt` and extract it. Open the folder containing `spider` and `examples/`. In PowerShell, use `.\spider.exe` in place of `./spider`.

Check `./spider --version` before using examples from a branch. For an exact match, use the examples inside your release archive. To try unreleased changes, choose **Code → Download ZIP** on the branch you're reading and [build the CLI](#build-and-run) in that folder.

### Read a page

The [harbor guide](examples/harbor-guide.html) mixes ferry directions, a boarding table, and links to other trips. Run this command to keep the directions and both boarding points.

```sh
./spider markdown examples/harbor-guide.html --focus
```

The output includes this table.

| Destination | Boarding point |
| --- | --- |
| Fish market | West Pier |
| Botanical garden | North Pier |

Choose [`prose` for a story or `markdown --main` for a broader page](docs/pages/api.md#choose-a-markdown-reader). The experimental `--focus` reader uses a layout model built into the CLI. [Compare all three outputs](examples/README.md#compare-readers-on-the-same-page) before choosing a reader for your pages.

For a table with a correction, [compare the whole cell with its current value](examples/README.md#read-a-timetable-with-a-correction). You can keep the row in Markdown and select its active value for an import.

### Recover a missing article

The [marsh update](examples/marsh-update.html) includes a title and author, but the story arrives in separate HTML fragments. With Spider 0.69 or later, try this offline.

```sh
./spider article examples/marsh-update.html --resolve-streams --text
```

Look for the bird count in the third paragraph. The reader tries the saved fragments only when the first pass finds no body. It runs no JavaScript. [Check the source before answering](docs/agents.md#check-a-saved-article-before-answering).

### Catch a stale price

A [store](examples/changed.html) marks a notebook down from `49.00` to `29.00`. The old CSS class now points at the crossed-out price.

```html
<s class="price">49.00</s><strong itemprop="price">29.00</strong>
```

Check what the original selector sees.

```sh
./spider extract examples/changed.html --css .price --values
```

You get `["49.00"]` and a successful exit. Now check the same page against a [saved baseline](examples/regression.json).

```sh
./spider extract examples/changed.html --baseline examples/regression.json
```

Spider exits with code `1`. The [schema](examples/product.json) checks `.price` against a second selector, `[itemprop=price]`, which found `29.00`. In the returned array, the product row has `ok: false` and `data.price` is `null`. The price entry in `checks` reports `conflict` and preserves both observations for review.

Try `original.html` in the second command to see a passing result. [Record your own baseline and run it in CI →](docs/pages/start.md#record-a-baseline)

## What do you want to scrape?

| Task | Where to start |
| --- | --- |
| Read a story or a timetable | [Article text](docs/articles.md) · [Links in a story](examples/README.md#check-a-list-against-the-story) · [Lists and directories](docs/collections.md) |
| Collect products and prices | [Embedded JSON-LD](docs/jsonld.md) · [Discover records](docs/discover.md) · [Follow detail pages](docs/detail.md) |
| Handle a redesign | [Inspect a conflict](docs/inspect.md) · [Review suggested selectors](docs/adaptive.md) |
| Crawl a site you have permission to access | [Resume a crawl](docs/pages/guide.md#resume-after-interruption) · [Render JavaScript](docs/browser.md) · [Export saved pages](docs/offline.md) |
| Use Spider in an application | [Blood](docs/pages/api.md#blood-library) · [Python, Node.js, and Rust](docs/integrations.md) |
| Connect an agent | [Check a fact in context](docs/agents.md#verify-a-fact-in-a-guide) · [Handle exit codes](docs/agents.md#handle-the-exit-code) · [Offline MCP](docs/pages/guide.md#connect-an-mcp-client) · [Web MCP](docs/webmcp.md) · [llms.txt](docs/llms.txt) |

## Compare readers

On **775 previously studied articles**, Spider 0.70 averaged 0.9553 word F1 by default and 0.9566 with the retry enabled. Trafilatura averaged 0.9476 and returned text for all four articles the retry missed. It led on the 150-article group, where two Spider answers lost ground.

On **253 mixed pages**, `markdown --focus` scored higher on average by site. Trafilatura won more individual pages. [Compare accuracy, speed, and memory](benchmarks/regions/READERS70.md) before choosing a reader.

[Read several saved pages with one worker](examples/README.md#read-several-pages-with-one-worker) or [check a product offer](docs/agents.md#check-a-product-offer).

## Build and run

Open the checkout containing `package.blood`. With [Blood 0.0.27](https://github.com/anomalyco/blood/releases/tag/v0.0.27), Clang 16 or later, and Git installed, run these commands on Linux x86-64.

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

[MIT](LICENSE) © 2026 mstuart. See [third-party notices](THIRD-PARTY-NOTICES.md).
