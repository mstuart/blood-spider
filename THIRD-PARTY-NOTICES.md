# Third-party notices

The native executable uses the [Blood 0.0.27 runtime, standard library and official packages](https://github.com/anomalyco/blood/tree/v0.0.27) and [bsoup 0.3.3](https://github.com/dallas-ng/bsoup/tree/v0.3.3). Their license terms and the notices distributed with them are included here.

- [Blood license](notices/Blood-LICENSE), [Blood notices](notices/Blood-NOTICES.md) and [Unicode license](notices/UNICODE-LICENSE.txt)
- [bsoup license](notices/bsoup-LICENSE) and [bsoup notices](notices/bsoup-NOTICES.md)

[blood-proptest](https://github.com/mstuart/blood-proptest) is an MIT-licensed test dependency. The optional renderer uses [Playwright Core](https://github.com/microsoft/playwright) under Apache-2.0. The optional HTTP bridge uses the [Model Context Protocol TypeScript SDK](https://github.com/modelcontextprotocol/typescript-sdk) under MIT. The optional HTTPS helper dynamically links the system [libcurl](https://curl.se/docs/copyright.html) under the curl license. Install Node.js, Chromium and curl separately. Their executables are distributed by their respective projects.

The optional `markdown --focus` reader uses layout scores fitted on a [screened subset](benchmarks/regions/FOCUS.md) of [WebMainBench](https://huggingface.co/datasets/opendatalab/WebMainBench/tree/5da0972e9b58d0c7891ae75053ced97c268f52e3) by OpenDataLab. The dataset lists the [Apache License 2.0](notices/WebMainBench-LICENSE). Spider converts numeric features from the training subset into integer decision trees. It does not distribute source pages or annotations. Individual pages may have separate rights.

The documentation build includes the Geist, Geist Mono and Newsreader font licenses alongside the self-hosted font files.
