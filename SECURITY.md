# Blood Spider security policy

## Report a security issue

Keep the details private. On the [Security tab](https://github.com/mstuart/blood-spider/security), choose **Report a vulnerability** if GitHub offers it.

If the button is missing, [request a private reporting channel](https://github.com/mstuart/blood-spider/issues/new?title=Private%20reporting%20channel%20request). In the public issue, ask only how to contact the maintainer privately. Wait for a private channel before sharing technical details. Leave out affected URLs, logs, files, and reproduction steps.

In the private report, include the Spider version or commit, your operating system, the command or API involved, and what happened. Use a small, synthetic fixture when possible. Remove credentials, cookies, and personal information.

## Choose which programs to trust

Run Spider from a trusted checkout or release directory. Check the [helper programs](README.md#which-tools-does-spider-run) on your `PATH` and review any custom adapter, worker, or browser plan before use. If an agent selects pages, keep executable paths and write destinations under your control.

- For HTTPS, the default transport passes the URL to curl as an argument. Keep secrets out of URLs, which may appear in local process listings.
- Full XPath sends the document and expression to a fixed Python program over standard input. Python's isolated mode changes how it loads modules. The process still has your operating system permissions.
- `--renderer` passes the adapter path to Node.js and sends the HTML, URL, and timeout over standard input. A custom adapter runs with your permissions. A [live browser plan](docs/browser.md) can interact with a site.
- `--https-pool` launches the executable you specify and sends requests over a pipe. Use the [matching worker](docs/https.md) from a trusted build.

## Protect page data and crawl state

The [native HTTP client](src/network.blood) uses Blood's `tls.Disabled` for plain HTTP. Spider uses curl for HTTPS by default and libcurl with the bundled HTTPS worker. Keep curl, its TLS backend, and your trust store up to date. Blood's own [cryptography and TLS](https://github.com/anomalyco/blood/blob/v0.0.27/.github/SECURITY.md#cryptography-and-tls) are unaudited.

Spider uses SHA-256 to check saved crawl data, identify cached pages, and recognize repeated worker replies. These checks cannot establish who supplied a file or a reply. Resume only from state you trust. Protect checkpoints, journals, caches, and cookie jars as you would the original pages and session data.

## Review the example client's permissions

The [client tests](examples/client/package.blood) pin Spider to a Git commit and Blood to a toolchain version. The grants for `spider → http` and `spider → http → tls.io` cover the capabilities those packages declare, including file and network access. The HTTP package also requires permission to start processes. Review these grants when updating the pins. To try extraction without building the client or fetching its dependencies, use the [offline CLI examples](README.md#try-it-offline).
