# ![Blood Spider](docs/public/cover.svg)

**Web scraping with built-in regression tests.** Blood Spider is an open-source CLI and Blood library for extracting structured data and article text. Save a page that works, then check what your scraper returns after a redesign.

[Download the CLI](https://github.com/mstuart/blood-spider/releases/latest) · [Get started](docs/pages/start.md) · [Examples](examples/README.md) · [Docs](docs/README.md) · [API](docs/pages/api.md) · [For agents](docs/agents.md)

## The selector still matches. The price is wrong.

A store marks a notebook down to **29.00**. After a redesign, the `.price` class moves to the crossed-out price.

```html
<s class="price">49.00</s><strong itemprop="price">29.00</strong>
```

## Try it offline

[Download a native archive](https://github.com/mstuart/blood-spider/releases/latest), verify it against `SHA256SUMS.txt`, and extract it. Open the folder containing `spider` and `examples/`. In PowerShell, use `.\spider.exe` in place of `./spider`. The archive includes the sample pages.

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

For article text or Markdown, start with a saved file. You can skip the schema.

```sh
./spider article examples/article.html --text
./spider markdown examples/harbor-guide.html --focus
```

The first command prints a ferry announcement. The second keeps the boarding table, including **North Pier** for the botanical garden. [Compare Markdown readers](docs/pages/api.md#choose-a-markdown-reader) before using the experimental `--focus` mode on a batch.

### Recover a missing article

On Spider 0.69 or later, [retry a story split across saved fragments](examples/README.md#recover-a-story-from-saved-fragments). The retry runs only when the first pass returns an empty body. [Check the source before answering](docs/agents.md#check-a-saved-article-before-answering).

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

On 775 previously studied articles, the Spider 0.70 candidate averaged **0.9553 word F1** and processed **574.5 pages/s**. Trafilatura 2.4 averaged **0.9476** and processed **33.8 pages/s**. We timed warmed workers processing the same saved pages on one Linux CPU. The timing excludes fetching and browser rendering.

Trafilatura returned text for all five articles Spider missed and led on the 150-article group. On 253 mixed pages, Spider led on average by site and Trafilatura won more individual pages. [See both F1 scores, memory, errors and timing methods](benchmarks/regions/READERS70.md).

## Build and run

For unreleased examples, use **Code → Download ZIP** on the branch you're reading. Open the checkout containing `package.blood`. With [Blood 0.0.27](https://github.com/anomalyco/blood/releases/tag/v0.0.27), Clang 16 or later, and Git installed, run these commands on Linux x86-64.

```sh
blood pkg fetch
blood build --release --frozen -o spider
./spider test examples/regression.json
```

Expect `{"ok":true,"changes":[]}`. See [Homebrew](docs/homebrew.md) or [Docker](docs/docker.md) for other installation options.

## Project

[Contribute](CONTRIBUTING.md) · [Benchmarks](benchmarks/README.md) · [Scrapling comparison](CAPABILITIES.md) · [Release history](HISTORY.md) · [Agent skill](agent-skill/SKILL.md)

[![Blood checks](https://github.com/mstuart/blood-spider/actions/workflows/check.yml/badge.svg?branch=main)](https://github.com/mstuart/blood-spider/actions/workflows/check.yml) [![Latest release](https://img.shields.io/github/v/release/mstuart/blood-spider?color=dc460f&label=release)](https://github.com/mstuart/blood-spider/releases/latest) [![MIT license](https://img.shields.io/badge/license-MIT-282828)](LICENSE)

[MIT](LICENSE) © 2026 mstuart. See [third-party notices](THIRD-PARTY-NOTICES.md).
