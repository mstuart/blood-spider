# Does the focus reader transfer to other WCXB sites?

Register this plan and the screen before opening the candidate inputs for this comparison. The question is whether Spider 0.67 can retain its mixed-page lead on previously unscored sites in the same collection. Earlier automated overlap checks processed WCXB test records. We cannot rule out unrecorded exposure. This is a transfer check within one corpus. It cannot establish performance on an independent dataset or answer the article question.

## Fix the inputs

Use the [pinned WCXB tree](https://github.com/Murrough-Foley/web-content-extraction-benchmark/tree/c039d5ee9f5a3a984a0e167e63aacd04e76e78a9) by Murrough Foley, © 2026, under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Derive scores, status counts, and hashes. Keep source HTML, references, URLs, and extracted text out of Git.

1. Run the [tree inventory](inventory.py). Of 511 test entries, remove all 257 articles and 74 listings or collections, including their prior exclusions. Remove all 32 remaining IDs also present in development. Verify the 148 candidate identities and paired object commitments before consulting labels.
2. Apply the [site and reference checks](README.md) and [screen](screen.py) twice against the same pinned sources. Compare each candidate with its peers and with the 14,928 external records in the public inventory. Exclude overlaps across sites according to the screen. Exclude the prior technical sites and the Rust documentation site. An extra check against the 621 restricted L3S-GN1 records is outside this public study. Keep that limitation with the results.
3. Require identical reports, including the exclusions. Keep all survivors. Report a zero-page cohort and stop if none qualify. Do not substitute other inputs. Record missing categories.
4. Before extraction, commit the resulting manifest and measurement plan. Use Spider 0.67.0 with SHA-256 `1630050141f83a7692a98dd6d0dc2ff439eafc58089e4babc55d5777d8f691ca` and Trafilatura 2.4.0. Freeze the environment and scripts. Disclose any execution failure and any protocol change before retrying.

## Score both readers

Use identical saved HTML. Ask Spider for `batch markdown --focus --large-file` and Trafilatura for Markdown without comments. Use the [same text normalization and counting rules](../../webmain/run.py) as the [earlier comparison](../mixed_sites/PROTOCOL.md). Score word and consecutive four-token F1 per page, including repetitions. Count empty responses and extraction errors separately and assign both zero F1. Keep every selected page.

Give every site equal weight after averaging its pages. Also report equal-page averages, per-type results, and word F1 wins, ties, and losses. For ten or more sites, resample paired site differences in word F1 10,000 times with replacement using Python seed 6600. Report sorted values 249 and 9749 as a descriptive 95% interval. For smaller samples, omit the interval. Keep this result separate from all development groups. Do not change extraction rules based on these pages before reporting the result.

## Measure cost

Pin both workers to the same logical Linux CPU, warm them on one full pass, and time four paired passes. Use the same order for both readers within each pair and alternate which reader goes first. Exclude startup, corpus access, and scoring. Report throughput, the median paired elapsed-time ratio, and retained proportional set size (PSS) after passes. PSS snapshots can miss memory peaks. A timeout, broken worker, or change in status or output hashes invalidates the run. Repeat with fresh workers and compare the per-page rows.
