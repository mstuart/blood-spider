# Install Blood Spider with Homebrew

The release workflow builds a Homebrew formula for Apple silicon Macs and for Linux on x86-64 and ARM64. It installs the native `spider` CLI and the optional [`spider-pool` helper](https.md) and uses Homebrew's curl for HTTPS, cookies and request plans. Spider requires curl 8.4 or later. Windows x86-64 users can download the separate ZIP from the same [GitHub release](https://github.com/mstuart/blood-spider/releases).

## Install from a release

Use [GitHub CLI](https://cli.github.com/) to download the formula and checksums into a new directory. Verify the formula against the release checksum and review it before installing it. A formula runs Ruby code on your machine.

```sh
mkdir spider-release
cd spider-release
gh release download v0.34.0 --repo mstuart/blood-spider \
  --pattern blood-spider.rb --pattern SHA256SUMS.txt
grep '  blood-spider\.rb$' SHA256SUMS.txt | shasum -a 256 -c -
cat blood-spider.rb
```

Expect `blood-spider.rb: OK`. Stop if the check fails. The checksum detects file changes relative to the release manifest. You still need to trust the release publisher.

Create a local [Homebrew tap](https://docs.brew.sh/How-to-Create-and-Maintain-a-Tap) for the formula. Skip the first command if you already use this tap. Homebrew selects the archive for your platform and checks its SHA-256 digest before installation.

```sh
brew tap-new local/spider-tools
install -m 0644 blood-spider.rb "$(brew --repo local/spider-tools)/Formula/blood-spider.rb"
brew install local/spider-tools/blood-spider
brew test local/spider-tools/blood-spider
spider --version
```

Expect `spider 0.34.0`. The formula test also extracts a heading from a local HTML file. To upgrade, verify and copy the new formula into the same tap, then run `brew upgrade local/spider-tools/blood-spider`.

## Add browser support

Offline extraction and native MCP work with the installed CLI. [Browser plans and interactive sessions](browser.md#try-it-locally) also require the matching source tree, Node.js 22 or later, the locked renderer dependencies, and sandboxed Chromium. Run `spider browser` from that tree's root. The [optional MCP bridge](webmcp.md#add-a-local-http-transport) needs Node.js 24 and the bridge dependencies.

To use the Homebrew executable for browser validation and the MCP bridge, set this variable in the shell that starts the adapter.

```sh
export SPIDER_BIN="$(brew --prefix blood-spider)/bin/spider"
```

## Generate the formula for a release

Run these commands from the repository root after the [native distribution workflow](../.github/workflows/release.yml) collects the release archives in `dist/`. Use Python 3 to generate the Ruby source and Ruby to check its syntax.

```sh
mkdir -p Formula
python3 scripts/formula.py dist > Formula/blood-spider.rb
ruby -c Formula/blood-spider.rb
```

Expect `Syntax OK`. The generator reads the version from [the package builder](../scripts/package.py) and checks all four archives for the expected executable. It records the Windows ZIP checksum in a comment and uses each tarball's checksum for the corresponding platform. The release workflow writes the same formula to `dist/blood-spider.rb` for distribution. If you rebuild an archive, regenerate the formula and release checksums together.
