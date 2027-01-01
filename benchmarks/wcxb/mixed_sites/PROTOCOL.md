# How well does focus handle other page types?

Can the focus reader extract the main text of unfamiliar layouts beyond articles, listings, and collections? This plan precedes the site audit and reader runs. Use Spider 0.66.0 and Trafilatura 2.4.0 without changing extraction or choosing a reader per page.

Use the pinned [WCXB collection](https://github.com/Murrough-Foley/web-content-extraction-benchmark/tree/c039d5ee9f5a3a984a0e167e63aacd04e76e78a9), © 2026 Murrough Foley, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Select a subset and keep the original reference text. Publish hashes and derived counts only. Earlier audits processed this public collection. A first reader comparison here could test transfer to other sites within WCXB. It cannot establish accuracy on an independent corpus or on articles. The [annotation process](../PROTOCOL.md) can favor familiar systems.

## Choose the pages before running either reader

1. Start with all 1,497 development records. Exclude 139 numeric IDs shared with the test split. Use the unambiguous page types to remove articles, listings, and collections. Expect 458 candidates. Check the inventory before proceeding.
2. Require a usable site, valid UTF-8 HTML, and at least 36 reference tokens. Apply the [publisher screen](../../publishers/screen.py). At least 80% of the reference words and 50% of its four-token sequences must occur in the source with multiplicity. The UTF-8 JSON string for the page must fit the common 4 MiB request limit before the newline.
3. Check the [15,030-record inventory](../../technical/overlap.py), including previously excluded records. Compare each candidate with every other record. Omit only the candidate's own WCXB record. Check candidate pairs for reused content. Use the existing URL, site, HTML, reference, and phrase overlap rules. Also exclude the technical corpus sites and the Rust documentation site. Propagate exclusions by site as in the publisher audit.
4. Record every exclusion and keep all survivors, including small groups. If no page qualifies, report the empty selection. Do not substitute pages. Freeze the membership, measurement code, software versions, and executable digest before running readers.

## Score every retained page

Use identical HTML. Run Spider `batch markdown --focus --large-file` and Trafilatura with Markdown output and comments disabled. Use the [WebMainBench text scorer](../../webmain/run.py) to convert each Markdown answer to plain text and normalize Unicode, case, and word boundaries. Count repeated words and consecutive four-token sequences. Score F1 separately per page. Empty results and extraction failures score zero. Report both counts.

Average within each site, then across sites with equal weight. Also publish equal-page means and a breakdown by page type. Count word F1 wins, ties, and losses by page. Give a descriptive interval for the site mean of paired word F1 differences, Spider minus Trafilatura. Resample sites with replacement 10,000 times using Python seed 6600 and take sorted indices 249 and 9749. A narrow interval cannot account for selection or annotation bias.

## Measure worker costs

Pin both workers to one logical Linux CPU. Warm them with one complete pass and run four timed passes in matched orders. Alternate which reader goes first. Require stable status and output hashes across passes. Record throughput, paired elapsed time, and retained proportional set size after each pass. Exclude startup, downloading, and scoring. These snapshots can miss memory peaks. A broken worker, timeout, or inconsistent replay invalidates the timing run. Disclose the failure before retrying.

Once the results are known, use these pages as development checks. Keep their scores separate from the earlier comparisons.
