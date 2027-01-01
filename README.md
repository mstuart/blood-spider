# ![Blood Spider](docs/public/cover.svg)

**Read articles, extract typed records, and catch broken selectors.** Blood Spider is a web scraper for the command line and Blood applications.

[Get started](docs/pages/start.md) · [Examples](examples/README.md) · [Documentation](docs/README.md) · [API reference](docs/pages/api.md) · [For agents](docs/agents.md) · [Releases](https://github.com/mstuart/blood-spider/releases)

[![Blood checks](https://github.com/mstuart/blood-spider/actions/workflows/check.yml/badge.svg?branch=main)](https://github.com/mstuart/blood-spider/actions/workflows/check.yml) [![Latest release](https://img.shields.io/github/v/release/mstuart/blood-spider?color=dc460f&label=release)](https://github.com/mstuart/blood-spider/releases/latest) [![MIT license](https://img.shields.io/badge/license-MIT-282828)](LICENSE)

On this research branch, [retry an empty article from saved HTML fragments](docs/articles.md#recover-a-story-split-across-saved-html). Build the branch to use `--resolve-streams`. The default reader still runs first.

## Try it offline

[Download the native CLI](https://github.com/mstuart/blood-spider/releases/latest) for Linux x86-64 or ARM64, Apple silicon, or Windows x86-64. Verify your archive against `SHA256SUMS.txt` and extract it. Open the folder containing `spider` and `examples/`. In PowerShell, use `.\spider.exe` in place of `./spider`.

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
| Read a story or a timetable | [Article text](docs/articles.md) · [Lists and directories](docs/collections.md) |
| Collect products and prices | [Embedded JSON-LD](docs/jsonld.md) · [Discover records](docs/discover.md) · [Follow detail pages](docs/detail.md) |
| Handle a redesign | [Inspect a conflict](docs/inspect.md) · [Review suggested selectors](docs/adaptive.md) |
| Crawl a site you have permission to access | [Resume a crawl](docs/pages/guide.md#resume-after-interruption) · [Render JavaScript](docs/browser.md) · [Export saved pages](docs/offline.md) |
| Use Spider in an application | [Blood](docs/pages/api.md#blood-library) · [Python, Node.js, and Rust](docs/integrations.md) |
| Connect an agent | [Check a fact in context](docs/agents.md#verify-a-fact-in-a-guide) · [Handle exit codes](docs/agents.md#handle-the-exit-code) · [Offline MCP](docs/pages/guide.md#connect-an-mcp-client) · [Web MCP](docs/webmcp.md) · [llms.txt](docs/llms.txt) |

## Compare readers

[Read several pages with one worker](examples/README.md#read-several-pages-with-one-worker). On 253 mixed pages, Spider 0.68 matched every 0.67 output. Median paired time fell by 20.6% in one run and 12.1% in a repeat.

Spider scored higher than Trafilatura on **775 articles combined** and on both WebMainBench groups. Trafilatura won the 150-article group and returned text on all five articles where Spider found no body.

On [240 other sites](benchmarks/wcxb/mixed_sites/), the first comparison was close. We used those pages to improve glossary links, lists, and product descriptions. Trafilatura still leads on documentation and products.

On [92 more sites](benchmarks/wcxb/transfer/), Spider scored higher on average. Trafilatura won more pages. [Compare the scores, speed, and memory use](benchmarks/regions/READERS68.md).

[Try the glossary example](examples/README.md#keep-links-with-their-definitions) or [check a product offer](docs/agents.md#check-a-product-offer) before importing a price.

## Build and run

Open the checkout containing `package.blood`. With [Blood 0.0.27](https://github.com/anomalyco/blood/releases/tag/v0.0.27), Clang 16 or later, and Git installed, run these commands on Linux x86-64.

```sh
blood pkg fetch
blood build --release --frozen -o spider
./spider test examples/regression.json
```

Expect `{"ok":true,"changes":[]}`. See [Homebrew](docs/homebrew.md) or [Docker](docs/docker.md) for other installation options.

## Project

[Contribute](CONTRIBUTING.md) · [Benchmarks](benchmarks/README.md) · [Scrapling comparison](CAPABILITIES.md) · [Release history](HISTORY.md) · [Agent skill](agent-skill/SKILL.md)

[MIT](LICENSE) © 2026 mstuart. See [third-party notices](THIRD-PARTY-NOTICES.md).
