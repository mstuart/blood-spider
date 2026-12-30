# Blood Spider 0.2.0

Spider now reuses plain HTTP connections during a crawl. The [benchmark suite](https://github.com/mstuart/blood-spider/tree/v0.2.0/benchmarks) includes saved-page and loopback measurements, raw samples and the previous release's results.

- Evaluate XPath 1.0 with `spider xpath` and Python 3 with lxml. Existing inline selectors continue to use the native subset.
- Accept a validated replacement for a missing selector with `extract --baseline FILE --recover-at 75`. Leave the option out to review all candidates.
- Keep a Chromium page open over JSON Lines or MCP. The operator controls the allowed origin.
- Process seeds asynchronously and resume workers through a SQLite coordinator. The optional pipeline requires Python 3.11 or newer.
- Install a native binary on Windows x86-64, macOS ARM64 or Linux x86-64 and ARM64. Verify the selected archive against `SHA256SUMS.txt`. The [Homebrew guide](https://github.com/mstuart/blood-spider/blob/v0.2.0/docs/homebrew.md) explains the included formula.

## Upgrade from 0.1.0

CLI users can keep existing schemas, snapshots and commands. Plain HTTP fetches now connect directly. For a mandatory proxy, review network policy before upgrading. HTTPS, cookie jars and explicit request plans still require curl 8.4 or newer.

Blood consumers must update the grants in their [package manifest](https://github.com/mstuart/blood-spider/blob/v0.2.0/examples/client/package.blood). Network calls now require `http.Client`. Scope the reactor around the whole crawl as in the [hooks example](https://github.com/mstuart/blood-spider/blob/v0.2.0/examples/hooks/src/main.blood). Build with Blood 0.0.27.
