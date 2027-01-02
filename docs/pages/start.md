# Catch a wrong price

A store redesign leaves the `.price` class on a crossed-out price. Your selector still matches, but it returns `49.00` for a product that costs `29.00`. Use Blood Spider to catch the mismatch and turn the original page into a regression test. All three sample pages work offline.

## Install the CLI

Choose one method. You can run the native CLI without installing the Blood compiler. The 0.70.0 packages support Linux x86-64 and ARM64 with glibc 2.38 or newer, macOS 15 or newer on Apple silicon, and Windows x86-64.

### Run once with npx or uvx

These commands run the CLI from a GitHub release. Both print `spider 0.70.0`. The first run needs a network connection. Neither adds `spider` to your shell's search path.

With Node.js 20 or later, run this command.

```sh
npx --yes https://github.com/mstuart/blood-spider/releases/download/v0.70.0/blood-spider-cli-0.70.0.tgz --version
```

With [uv](https://docs.astral.sh/uv/) and Python 3.10 or later, let uv select your platform's wheel.

```sh
uvx --no-index --find-links https://github.com/mstuart/blood-spider/releases/expanded_assets/v0.70.0 blood-spider --version
```

Replace `--version` with any CLI arguments, such as `extract page.html --css h1 --values`. To keep the CLI and the client in a project, [install a bundled package](../integrations.md#install-the-cli-and-client-together).

### Homebrew

```sh
brew tap mstuart/spider https://github.com/mstuart/blood-spider
brew install mstuart/spider/blood-spider
```

[Homebrew](../homebrew.md) installs the CLI, the HTTPS worker, and curl. For updates, run `brew update` and then `brew upgrade mstuart/spider/blood-spider`.

### Windows with Scoop

Run this in PowerShell with [Scoop](https://scoop.sh/) installed.

```powershell
scoop install https://raw.githubusercontent.com/mstuart/blood-spider/main/bucket/blood-spider.json
```

Scoop checks the ZIP against the [manifest](../../bucket/blood-spider.json) and adds `spider` to your path. Use `scoop update blood-spider` to update or `scoop uninstall blood-spider` to remove it.

### macOS or Linux without Homebrew

[Review the installer](../../install.sh) before running it. It checks the archive's SHA-256 digest, runs `spider --version`, and installs only the CLI. It needs curl, tar, and either `sha256sum` or `shasum`.

```sh
curl -fsSL https://raw.githubusercontent.com/mstuart/blood-spider/main/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
```

Add the `export` line to your shell profile to keep the command available in new terminals. The installer leaves your profile unchanged. It accepts an identical binary and preserves a different file at the same path. To upgrade, move the previous `~/.local/bin/spider` aside and rerun the installer. To uninstall, remove the binary you installed.

### Check the installation

Run these commands from any directory in your shell or PowerShell. The second command sends one HTML string to the CLI without fetching a page.

```sh
spider --version
echo '"<h1>Fern</h1>"' | spider batch css h1
```

Expect `spider 0.70.0` and `{"ok":true,"values":["Fern"]}`. If you get another version, run `command -v spider` or `Get-Command spider` in PowerShell to see which executable your shell picked.

To follow the price tutorial with an installed CLI, [download the tagged source ZIP](https://github.com/mstuart/blood-spider/archive/refs/tags/v0.70.0.zip). Extract it and open the directory containing `examples/`. Use `spider` in place of `./spider` below. [Try one selector](#try-one-selector).

## Download the CLI

For the CLI and examples together, [download a native archive](https://github.com/mstuart/blood-spider/releases/tag/v0.70.0) for your platform. Check the archive against `SHA256SUMS.txt` on the release page and extract it. The CLI and `examples/` are in the same folder.

Open a terminal in that folder. Run `./spider --version` and expect `spider 0.70.0`. In PowerShell, use `.\spider.exe` in place of `./spider`. [Try one selector](#try-one-selector) to continue.

## Build the CLI

To build from source on Linux x86-64, install [Blood 0.0.27](https://github.com/anomalyco/blood/releases/tag/v0.0.27), Clang 16 or later, and Git. The first dependency fetch needs access to GitHub. For other installation options, see [Homebrew](../homebrew.md) or [Docker](../docker.md).

1. Clone the repository. If you downloaded the source ZIP, open the extracted directory containing `package.blood` and skip to step 2.

```sh
git clone --branch v0.70.0 --depth 1 https://github.com/mstuart/blood-spider.git
cd blood-spider
```

2. Fetch the dependencies and build the CLI.

```sh
blood pkg fetch
blood build --release --frozen -o spider
./spider --version
```

Expect `spider 0.70.0`. Run the remaining commands from this directory.

## Try one selector

Read the heading in [original.html](../../examples/original.html). The `--values` flag returns a JSON array of matching strings.

```sh
./spider extract examples/original.html --css h1 --values
```

Expect `["Field Notes"]`. To read the product identifier, replace `--css h1` with `--xpath '//article/@data-sku'`. You should get `["FN-01"]`. For a Markdown table, replace `--values` with `--format markdown`.

## Record a baseline

The [product schema](../../examples/product.json) selects one row per `article` and uses the SKU to identify the product. A second CSS selector called a **witness** checks the price independently. On the original page, both selectors match the same `span`.

```json
{
  "name": "price",
  "css": ".price",
  "witness": "[itemprop=price]",
  "type": "number"
}
```

Run the full schema and check the row before recording it.

```sh
./spider extract examples/original.html --schema examples/product.json
```

Look for `"ok":true` and this `data` object in the result.

```json
{ "sku": "FN-01", "title": "Field Notes", "price": 29.0 }
```

Save the reviewed page as a baseline. The snapshot includes the HTML, schema, expected values, and structural fingerprints. Keep snapshots containing private data out of version control. The `--output` flag replaces an existing file at the same path.

```sh
./spider record examples/original.html --schema examples/product.json --output baseline.json
./spider test baseline.json
```

The first command writes `baseline.json` silently. The test runs the saved schema on the saved page and prints `{"ok":true,"changes":[]}`.

## Try the redesign

In [changed.html](../../examples/changed.html), the store moves the current price to a new element.

```html
<s class="price">49.00</s>
<strong itemprop="price">29.00</strong>
```

Try the original selector alone.

```sh
./spider extract examples/changed.html --css .price --values
```

The command succeeds and prints `["49.00"]`. Now check the same page against your baseline.

```sh
./spider extract examples/changed.html --baseline baseline.json
```

Expect exit code `1`. In `checks`, the `price` entry reports `conflict`. Its `value` is `"49.00"` and its `witness_value` is `"29.00"`. Spider sets `ok` to `false` and `data.price` to `null` so your importer can reject the row.

To see which elements supplied the two prices, save an [offline report](../inspect.md).

```sh
./spider inspect examples/changed.html --baseline baseline.json --output review.html
```

This also exits with `1` and writes `review.html`. Open it in a browser, select **price**, and switch between **Primary** and **Witness**.

In [moved.html](../../examples/moved.html), the store removes the `.price` class entirely.

```sh
./spider extract examples/moved.html --baseline baseline.json
```

This time the witness alone finds `29.00`. The price check reports `candidate`, the exported price stays `null`, and Spider exits with `1`. Review the suggested selector in `detail` before you [update the baseline](guide.md#update-a-baseline). Spider leaves your schema unchanged.

## Add the test to CI

Use the snapshot shipped with the project to check for changes in the extraction engine on every build. This command runs offline and should exit with `0`.

```sh
./spider test examples/regression.json
```

To check a fresh capture against your own snapshot, pass the saved HTML file to `--against`. The redesigned page demonstrates a failing test.

```sh
./spider test baseline.json --against examples/changed.html
```

The test exits with `1` and identifies the affected product and field.

```json
{
  "ok": false,
  "changes": [
    {
      "key": "FN-01",
      "field": "price",
      "reason": "conflict",
      "before": "29.00",
      "after": "49.00"
    }
  ]
}
```

Here, `after` is the text the primary selector found. Use `extract --baseline` to see both observations before deciding which price to accept.

## Troubleshoot the example

| Symptom                                                          | What to check                                                                                                                                                                                                                                                                |
| ---------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `expected a regular file` with exit code `2`                     | Check the input paths with `ls -l`. A missing file can trigger this error. Run from the directory containing `examples/` and [record the baseline](#record-a-baseline) before using it. The limits here are 2 MiB for HTML, 128 KiB for a schema, and 16 MiB for a snapshot. |
| `[]` with exit code `1`                                          | The selector matched nothing. Try `--css h1 --values` on the original page. If it returns `["Field Notes"]`, check the selector against the HTML in the file you're reading.                                                                                                 |
| `cannot record unverified fields or multiple rows without a key` | Run `extract --schema` on the same file and inspect `checks`. Use `original.html` for this example. For your own pages, [give each row a unique key](guide.md#define-a-row-and-its-identity) and resolve failed checks before recording again.                               |

See the [exit code reference](api.md#exit-codes-and-output) for other failures.

## Read a page with a table and links

The [harbor guide](../../examples/harbor-guide.html) mixes boarding instructions, a table, and links to other trips. Compare `--main` and the experimental `--focus` reader on this saved page.

```sh
./spider markdown examples/harbor-guide.html --main
./spider markdown examples/harbor-guide.html --focus
```

Both commands keep the boarding instructions. Only `--main` keeps the links under `More trips`. For a [story body](../query.md#read-the-body-of-a-story), use `prose`. [Compare the readers](api.md#choose-a-markdown-reader) before processing a batch.

If you need a specific boarding point, select it directly from the saved page.

```sh
./spider extract examples/harbor-guide.html --css 'tr:has(td:contains("Botanical garden")) td:last-child' --values
```

Expect `["North Pier"]`. The selector finds the row containing `Botanical garden` and reads its last cell.

## Try your own page

For an unfamiliar layout, start by [discovering products and table rows](../discover.md), [reading an article](../articles.md), or [extracting a JSON-LD offer](../jsonld.md).

To [crawl a site](guide.md#crawl-one-origin), install curl 8.4 or later for HTTPS, cookie jars, and request plans. On Linux and macOS you can also [reuse HTTPS connections](../https.md).
