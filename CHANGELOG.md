# Blood Spider 0.17.1

This patch fixes three cases where an extraction could look successful and still return stale or incomplete data.

## Wait for a fresh API response

A request that starts before a click can finish redirecting after the click. Previously, the final response could satisfy `waitApi`. Spider now tracks the original request through the redirect chain. A fresh request can still follow redirects and satisfy the wait. Use a [field condition](https://github.com/mstuart/blood-spider/blob/v0.17.1/docs/browser.md) to distinguish responses that start after the same interaction.

## Keep tables in articles

The article reader now includes regular data tables directly inside a figure in an article. It skips mixed photo and table figures and tables marked for presentation.

On [480 previously scored articles](https://github.com/mstuart/blood-spider/tree/v0.17.1/benchmarks/figures), the change improved word F1 on nine pages and left the other 471 unchanged. The reader recovered 3,677 reference words and added 78 extra words. These pages informed development. The release workflow now checks the Linux archive on 2,305 saved pages.

## Keep Word identifiers and quantities separate

The optional [document reader](https://github.com/mstuart/blood-spider/blob/v0.17.1/docs/documents.md) now converts Word’s nonbreaking hyphens and positioned tabs to plain hyphens and tabs. A lot identifier like `AC-12` and the adjacent quantity `19 cartons` stay separate.

Use the renderer and document reader from this tag with the matching CLI. The previous release introduced [batch checks against several approved layouts](https://github.com/mstuart/blood-spider/releases/tag/v0.17.0).
