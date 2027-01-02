# Contribute to Blood Spider

For a possible security issue, [request a private reporting channel](SECURITY.md#report-a-security-issue) before sharing details.

[Build Spider](README.md#build-and-run) and run `python3 scripts/offline.py ./spider` to check the CLI on local examples. For a bug report, include the Spider version, the command, and a small HTML fixture that reproduces the result. Remove personal information, cookies, and private URLs.

## Change the scraper

Add a failing test for the behavior you want to change. Use a saved fixture or a loopback server. For a performance change, link the [benchmark](benchmarks/README.md) and report both the improvement and the cost on the same workload.

## Change the documentation

Edit `docs/pages/` for the quickstart, guide, or reference. Topic guides live in `docs/`. Update `examples/README.md` for the examples page and the downloadable archive. Add new files to Git before building the site so its archives include them.

Use Node.js 24, Info-ZIP, and Python 3. Set `CHROMIUM_PATH` to an installed Chrome or Chromium executable, or run `npx playwright install chromium` in `docs/` after installing dependencies.

```sh
cd docs
npm ci --ignore-scripts
```

The site and the [GitHub documentation index](docs/README.md) share the `pages` and `guideGroups` lists in `docs/build.mjs`. If you change either list, run `node build.mjs --write-index` from `docs/` and commit both `docs/README.md` and `docs/llms.txt`. The site build checks both indexes.

Run the checks from `docs/`.

```sh
npm run check
npm test
python3 -IB ../scripts/check_doc_links.py
python3 -IB ../scripts/check_site_archives.py
```

Run `npm start` from `docs/` for a local preview.

## Verify a checkout

Run these commands from the repository root after building the CLI.

```sh
blood check --frozen
blood lint
blood test --engine native --frozen
python3 scripts/offline.py ./spider
python3 scripts/article.py ./spider
python3 scripts/jsonld.py ./spider
python3 scripts/discover.py ./spider
python3 scripts/pagination.py ./spider
python3 scripts/resilience.py ./spider
python3 scripts/journal.py ./spider
python3 scripts/filters.py ./spider
python3 scripts/refresh.py ./spider
python3 scripts/offline_journal.py ./spider
python3 scripts/audit.py ./spider
python3 scripts/request_api.py
python3 scripts/memory.py ./spider
python3 -I benchmarks/quality/run.py --verify
python3 -I benchmarks/readability/run.py --verify
python3 benchmarks/articles/throughput.py --current --verify
python3 benchmarks/columns.py ./spider --check
python3 benchmarks/check_extraction.py ./spider
python3 -IBS scripts/read_mixed.py ./spider
python3 -IBS benchmarks/test_reader_evidence.py
python3 scripts/interactive.py ./spider
python3 scripts/network.py ./spider
python3 scripts/query.py ./spider
python3 scripts/workflows.py ./spider
python3 scripts/request.py ./spider
python3 scripts/jobs.py ./spider
python3 scripts/storefront.py ./spider
python3 scripts/mutations.py ./spider
python3 scripts/stream_limits.py ./spider
python3 benchmarks/verify.py
python3 benchmarks/spiders.py --verify
python3 scripts/webmcp.py ./spider
```

The [HTTPS tests](pool/README.md) also cover certificate verification and connection reuse. The network suite starts local servers on ephemeral loopback ports. Tests use [blood-proptest](https://github.com/mstuart/blood-proptest) to check 144 combinations of observed and expected prices.

The optional [MCP bridge tests](docs/webmcp.md#give-an-agent-one-browser-plan) require Node.js 24, Chromium and the locked dependencies in `bridge/` and `renderer/`. For the optional renderer tests, run `npm ci --prefix renderer --ignore-scripts`, then `python3 scripts/render.py ./spider` and `python3 scripts/browser.py ./spider` with a working Chromium sandbox.

## Refresh the CLI installers after a release

Use the published archives. Rebuilding the same tag can produce different checksums. From the checkout that matches the release version in `scripts/package.py`, download all four platforms into a new directory.

```sh
release=$(mktemp -d)
version=$(cd scripts && python3 -c 'from package import VERSION; print(VERSION)')
gh release download "v$version" --repo mstuart/blood-spider --dir "$release" \
  -p '*.tar.gz' -p '*windows-x86_64.zip' -p SHA256SUMS.txt
python3 scripts/refresh_installers.py "$release" --write
python3 scripts/refresh_installers.py "$release"
sh scripts/test_install.sh
python3 scripts/test_scoop_manifest.py
```

Review the changes to [Homebrew](Formula/blood-spider.rb), [Scoop](bucket/blood-spider.json), and [the shell installer](install.sh) together. Submit all three in one commit. The [installation workflow](.github/workflows/install.yml) tests the published binaries on macOS, Linux and Windows. Keep the previous pins until the new archives are public.

## Publish the npm package and Python wheels

Run [Registry packages](https://github.com/mstuart/blood-spider/actions/workflows/publish.yml) on `main` after updating the [installer pins](#refresh-the-cli-installers-after-a-release). Choose `check` to build and test without publishing. The workflow downloads the four released executables, verifies the pins, builds one npm archive and four Python wheels, and exercises both CLIs and clients on each supported platform.

You can rerun `check` after a release. It inspects the npm archive offline with `npm pack --dry-run`. Only the `npm` destination checks that the version is available for publication. It runs `npm publish --dry-run` before uploading the archive.

Review the minimum OS versions in [the package builder](scripts/registry.py) when changing toolchains. For Linux, check the glibc symbol versions on both architectures. On macOS, check the Mach-O deployment target. Keep the binary, notices, and matching client together.

Choose a destination only after the checks pass.

- `github` attaches the CLI archive, wheels, and `CLI-SHA256SUMS.txt` to the existing native release. It leaves existing assets intact.
- `pypi` uses a [trusted publisher](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/) for the `blood-spider` project. Use owner `mstuart`, repository `blood-spider`, file `publish.yml` and environment `pypi`.
- `npm` uses [trusted publishing](https://docs.npmjs.com/trusted-publishers/) for the existing package with the same owner, repository and workflow, and environment `npm`. The maintainer must publish the first tested tarball with an authenticated npm account before configuring trust.

For a local build, use the release directory from the previous section. Install Node.js 24 and Python 3.12 with setuptools 80.9.0. Build into an empty directory.

```sh
packages=$(mktemp -d)
python3 scripts/registry.py "$release" "$packages"
python3 scripts/check_registry.py "$packages"
```

The install check uses local files with the package indexes disabled. Each client must read a heading even when no other Spider executable is on its search path.

After publishing, use an empty directory outside the checkout to verify each public package. Check that both version commands print the release you just published. Both extraction commands should print `{"ok":true,"values":["Fern"]}`.

```sh
npx --yes blood-spider --version
echo '"<h1>Fern</h1>"' | npx --yes blood-spider batch css h1

uvx --refresh blood-spider --version
echo '"<h1>Fern</h1>"' | uvx blood-spider batch css h1
```

[npm scans new releases](https://github.blog/changelog/2026-07-28-npm-publish-time-malware-scanning-and-dual-use-metadata/) before installation. If npm accepts a publish but the download still returns 404 or the previous version, wait a few minutes and retry the install. Avoid publishing the same version again.
