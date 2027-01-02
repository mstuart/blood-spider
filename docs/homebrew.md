# Install Blood Spider with Homebrew

Use the project tap on Apple silicon Macs or Linux on x86-64 and ARM64. The tap lives in the Blood Spider repository. For Windows or a standalone binary, see [Install the CLI](pages/start.md#install-the-cli).

## Install and test

```sh
brew tap mstuart/spider https://github.com/mstuart/blood-spider
brew install mstuart/spider/blood-spider
spider --version
```

Expect `spider 0.70.0`. Keep the full formula name in the install command. It tells Homebrew which [formula](../Formula/blood-spider.rb) to use, even if another tap has a package with the same name.

Homebrew checks the archive's SHA-256 digest before installing `spider`, the [HTTPS worker](https.md) and the required notices. The CLI uses Homebrew's curl for HTTPS, cookies and request plans. You can check the version and run an offline extraction test at any time.

```sh
brew test mstuart/spider/blood-spider
```

If you previously installed the release formula in a local tap, run `brew list --formula --full-name` to see which tap owns it. To switch from the old `local/spider-tools` instructions, uninstall `local/spider-tools/blood-spider` before installing from the project tap.

## Upgrade or uninstall

To update the tap and install the newest packaged version, run these commands.

```sh
brew update
brew upgrade mstuart/spider/blood-spider
```

To remove Spider and the tap, run these commands.

```sh
brew uninstall mstuart/spider/blood-spider
brew untap mstuart/spider
```

## Add browser support

Offline extraction and native MCP work with the installed CLI. [Browser plans and interactive sessions](browser.md#try-it-locally) also require the matching source tree, Node.js 22 or later, the locked renderer dependencies, and sandboxed Chromium. Run `spider browser` from that tree's root. The [optional MCP bridge](webmcp.md#add-a-local-http-transport) needs Node.js 24 and the bridge dependencies.

To use the Homebrew executable for browser validation and the MCP bridge, set this variable in the shell that starts the adapter.

```sh
export SPIDER_BIN="$(brew --prefix mstuart/spider/blood-spider)/bin/spider"
```
