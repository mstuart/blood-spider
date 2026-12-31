# Blood Spider 0.28.0

## Process HTTPS pages before the window finishes

Use [`--rolling` with an HTTPS window of 17 through 64 pages](https://github.com/mstuart/blood-spider/blob/v0.28.0/docs/rolling.md#read-https-pages-as-they-arrive) to extract and release each available response. Output stays in discovery order. A late failure leaves completed rows on stdout. Check the exit status before you commit the results. Without this flag Spider still waits for the entire window.

## Check a form field against its group

Spider can flag a postal code that moves from shipping to billing even when the input label and a second selector still agree. It can [rebuild the group from the HTML in earlier snapshots and memory files](https://github.com/mstuart/blood-spider/blob/v0.28.0/docs/adaptive.md#check-a-form-field-against-its-label). Keep your originals for rollback. Older readers may reject new files that store the optional legend.

## Match labels split across elements

Use `//a[normalize-space(.)='Buy now']/@href` to match a link that places one word inside a nested element. [Check the targeted comparisons with lxml and Chromium](https://github.com/mstuart/blood-spider/tree/v0.28.0/benchmarks/xpath_strings).

## Recover interrupted queue claims

If the receiver could not have received a complete claim, Spider tries to release the lease immediately. An ambiguous final write retains the lease to avoid duplicate work. [Give each claimant its own output stream](https://github.com/mstuart/blood-spider/blob/v0.28.0/docs/frontier.md).

## Read long directories and deeply formatted stories

The main Markdown filter can keep long numbered or grouped directories and collapse repeated inline styles. The article reader can recover a single story inside a mislabeled page wrapper. [Compare both groups of known pages](https://github.com/mstuart/blood-spider/blob/v0.28.0/benchmarks/webmain/FOLLOWUP.md), including every changed score.
