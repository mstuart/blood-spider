# Proposed first comparison

Use the [entire selected cohort](SELECTION.md) for one prospective test of article text. This is a design proposal. The inventory establishes eligibility only. No scores or reader outputs belong in this directory until the protocol and executables are fixed and published.

## Commit before any reader runs

1. Reproduce the selection and verify the published manifest byte for byte. Keep the HTML, language map and cleaned references outside the checkout. Do not inspect individual cases or run exploratory readers on these sites.
2. Name one released Linux x86-64 Spider CLI, the immediately preceding release and one pinned Trafilatura version. Pin executable and release checksums, package versions, Python 3.12 patch version, selector and scorer hashes and manifest digest. Publish the protocol, scorer, synthetic tests and lock file in one commit before any extraction. Record the upstream article dates and disclose the possibility of prior use by all comparators.
3. Compare `spider article FILE --text --large-file` against Trafilatura's `extract(html, output_format="txt", include_comments=False)`. Supply identical saved UTF-8 inputs, with no URL, network, rendering or per-site settings. Use fresh processes with a 30-second wall limit per call for all readers. Count launch, runtime, decoding and timeout failures as errors. Record blank predictions, including CLI exit 1 with blank stdout, separately. All empty and failed predictions score zero. Keep every eligible page.
4. Run in ascending page ID digest order. For each page read with the newer Spider, the older Spider, then Trafilatura. Report interruptions and publish the first completed run. Keep counts, statuses and output digests. Reproduce them on replay. Never replace a failure with a retry or omit a reader or language after inspecting results.

## Score each site equally

Strip the paragraph tags and decode entities exactly as in the [selection code](audit_sites.py). Reuse the [WebMainBench tokenizer](../webmain/run.py) for the references and predictions. Each Han character counts separately. This is a custom text metric. It does not test article metadata, page rendering, speed, boilerplate-only rejection or the published ROUGE-L results.

For each page, take twice the multiset token overlap divided by the sum of token counts, with a zero score for a zero denominator. **Primary contrast** — subtract Trafilatura word F1 from the newer Spider's word F1 on each page, average differences within each registrable site, then take the unweighted mean of those site differences. This gives a site with one page the same weight as a site with many pages. Sample the full number of sites with replacement 10,000 times using Python's `random.Random(3201).choices` on the list of site means ordered by ascending site digest. Report the 250th and 9,750th sorted means counting from one. Report the estimated difference and interval even when the newer Spider is behind.

Also report the same paired site comparison with the previous Spider. Give per-reader site means, page means, empty and error counts, word and contiguous four-token F1, and page-level wins, losses and ties. Report descriptive counts and page means by recorded language, including site counts. Avoid broad language claims for groups with few distinct sites. Once scored, treat the cohort as development data.
