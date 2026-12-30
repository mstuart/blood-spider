# Blood Spider

[![Blood checks](https://github.com/mstuart/blood-spider/actions/workflows/check.yml/badge.svg?branch=main)](https://github.com/mstuart/blood-spider/actions/workflows/check.yml)

Extract typed records from HTML and catch selectors that silently pick the wrong value. Use Spider as a Blood library, a CLI for saved pages and resumable crawls, or an offline MCP server.

[Get started](docs/pages/start.md) · [Guide](docs/pages/guide.md) · [Reference](docs/pages/api.md) · [Examples](examples/)

## When the selector still matches

A store moves the current price into a new element and keeps the old CSS class on the crossed-out price.

```html
<s class="price">49.00</s>
<strong itemprop="price">29.00</strong>
```

The selector `.price` still returns exactly one number. The [product schema](examples/product.json) checks it against `[itemprop=price]` on the same product. When they disagree, Spider sets `data.price` to `null`, keeps both observations in `checks` and exits with code `1`. A downstream importer can reject the row.

## Build and run

Install [Blood 0.0.27](https://github.com/anomalyco/blood/releases/tag/v0.0.27), Clang and Git. The tested target is Linux x86-64. Live HTTP(S) requests use system curl 8.4 or later. The optional renderer needs Node.js and Chromium.

```sh
git clone https://github.com/mstuart/blood-spider.git
cd blood-spider
blood pkg fetch
blood build --release --frozen -o spider
./spider test examples/regression.json
```

Expect `{"ok":true,"changes":[]}`. The three layouts below use local HTML. The last two commands intentionally return exit code `1`.

```sh
./spider extract examples/original.html --baseline examples/regression.json
./spider extract examples/moved.html --baseline examples/regression.json
./spider extract examples/changed.html --baseline examples/regression.json
```

| Layout | Price check | Exported price |
| --- | --- | --- |
| [Original](examples/original.html) | Both selectors agree | `29.00` |
| [Moved](examples/moved.html) | `candidate`, with suggested CSS for review | `null` |
| [Conflict](examples/changed.html) | `conflict`, with both observed values | `null` |

## Choose a workflow

| Task | Command |
| --- | --- |
| Read all headings | `./spider extract examples/original.html --css h1` |
| Read an attribute with XPath | `./spider extract examples/original.html --xpath '//article/@data-sku'` |
| Export a table | `./spider extract examples/original.html --schema examples/product.json --format csv` |
| Generate a regression fixture | `./spider record examples/original.html --schema examples/product.json --output baseline.json` |
| Try a new selector offline | `./spider replay baseline.json --schema examples/product.json` |
| Compare today's page with a reference | `./spider test baseline.json --against examples/changed.html` |
| Compare two recordings | `./spider diff examples/regression.json baseline.json` |
| Run the MCP server | `./spider mcp` |

Run `./spider --help` for all commands. See the [reference](docs/pages/api.md) for the supported XPath subset, field types, confidence scores and limits.

## Crawl a website

Only crawl sites you have permission to access. The CLI accepts private addresses for local testing. Keep the seed URL and file paths under your control.

```sh
./spider crawl https://example.com --depth 2 --limit 5 --state queue.json --format jsonl --output pages.jsonl
./spider crawl https://example.com --depth 2 --limit 20 --state queue.json --resume --format jsonl --output pages.jsonl
```

Spider checks robots rules, stays on the original origin, and saves each completed batch. The second command returns previously saved pages and any new ones. The default is two concurrent requests. Set `--jobs 1` for sequential requests or `--cookies site.cookies` to persist a session. Keep state files private because they contain page bodies. See [how to resume a crawl](docs/pages/guide.md#crawl-one-origin).

## Use the library

The [client manifest](examples/client/package.blood) pins the source revision and shows Blood's capability grants. The [two consumer tests](examples/client/client_tests.blood) cover direct extraction and a conflict.

```blood
namespace examples

test "read a heading" {
    let spec = spider.parse_contract(
        r#"{"fields":[{"name":"title","css":"h1"}]}"#
    )?
    let rows = spider.extract("<h1>Field Notes</h1>", spec, [])?
    assert spider.verified(rows.view_of())
    assert rows[0].fields[0].value == "Field Notes"
}
```

```sh
cd examples/client
blood pkg lock
blood test --engine native --frozen
```

## Scope

Spider uses [bsoup](https://github.com/dallas-ng/bsoup) for HTML and CSS, Blood's MCP packages for stdio, and curl for HTTP and TLS. The [optional Chromium adapter](docs/pages/guide.md#render-inline-javascript) renders inline scripts from a captured document with external requests blocked. A site that loads its data from a separate API needs a different adapter or a prior capture.

The adaptive checks use structural signals within each row. They can miss an error if both selectors point to the same wrong value. Review a representative set of pages before adopting a new schema.

## Verify a checkout

Run these commands from the repository root after building the CLI.

```sh
blood check --frozen
blood lint
blood test --engine native --frozen
python3 scripts/offline.py ./spider
python3 scripts/interactive.py ./spider
python3 scripts/network.py ./spider
```

The network suite starts local servers on ephemeral loopback ports. Tests use [blood-proptest](https://github.com/mstuart/blood-proptest) to check 144 combinations of observed and expected prices.

For the optional renderer tests, run `npm ci --prefix renderer --ignore-scripts`, then `python3 scripts/render.py ./spider` with a working Chromium sandbox. To build the docs, use Node.js 24 and Info-ZIP. In `docs/`, run `npm ci --ignore-scripts`, `npm run check`, `npx playwright install chromium` and `npm test`. Run `npm start` to read the site locally.

## License

[MIT](LICENSE) © 2026 mstuart. See the [third-party notices](THIRD-PARTY-NOTICES.md) for dependency licenses.
