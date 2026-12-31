# WCXB listings and collections

Apply these rules before running any reader. Keep every selected page for every reader. Freeze the Spider 0.18.0 binary, dependency versions, manifest and scoring code before measuring the new cohort. No reader changes based on that cohort count as independent evidence.

## Selection

Use Murrough Foley's [Web Content eXtraction Benchmark](https://github.com/Murrough-Foley/web-content-extraction-benchmark/tree/c039d5ee9f5a3a984a0e167e63aacd04e76e78a9), © 2026 Murrough Foley, under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). We select subsets and compute digests and counts. No HTML or reference text is redistributed.

* Use the 72 previously explored WCXB **test** listings and collections with reference text as Spider development checks. Their results are susceptible to tuning.
* For the separate evaluation use all **dev** listings and collections outside the domains below. Exclude the 139 numeric IDs also present in test before looking up development labels because the index records only the test entry. Read only target labels. Never open any WCXB HTML for selection.
* Exclude every domain in the WCXB test index and every domain of a non-target dev record. This covers Spider's scored and reserved WCXB articles. Also exclude sites identified by the [prior audit](../wcxb/audit.py) for 181 Scrapinghub, 1,018 Trafilatura, 134 Readeck and 500 Dragnet pages. Use source, canonical and Open Graph addresses from those four legacy corpora and infer domains from repeated links when source addresses are missing. Group domains with Courlan 1.5.0.
* Require a nonempty reference with Unicode word tokens and agreement between label and index on type and registrable domain. Exclude any dev HTML Git object also present in test, non-target dev or another dev candidate. Use Git tree object IDs without opening the HTML. Record all exclusions, counts and the selected IDs. The WCXB source revision fixes every object.

Prior automated overlap checks processed the public development data. These are new evaluation domains for this Spider comparison, with no guarantee other readers have never seen them. Domain checks can miss aliases, alternate source URLs, duplicate content and shared templates. See the [article protocol](../wcxb/PROTOCOL.md) for limitations of WCXB's model-assisted annotations and human review.

## Measurement

Use CPython 3.12 and [pinned packages](../articles/requirements.txt). Run the same Spider 0.18.0 executable once per page per mode with `collection FILE --text` and `article FILE --text`. Start a fresh process with a 30-second timeout. Exit 1 with blank output counts as an abstention. Other nonzero exits, invalid UTF-8 and timeouts count as errors. Give Trafilatura 2.4.0 the same HTML decoded as UTF-8 with `include_comments=False` and otherwise default settings. Count None as an abstention and exceptions as errors. No URL, rendering, network fetch or page type is supplied to readers. Score every failure or abstention as empty. Do not use running time for ranking.

The primary comparison is **collection minus Trafilatura on mean page word F1 across the entire evaluation cohort**. Use the [existing WCXB scorer](../wcxb/run.py). Count repeated Unicode words using Python `re.findall(r"\w+", text.lower())`, ignoring order. Average each page's precision, recall and F1 separately, with zero for no overlap. Report paired 95% bootstrap intervals for mean differences by sampling whole registrable domains with replacement, retaining page weights, 10,000 draws with random seed 1800, inclusive 2.5th and 97.5th percentiles.

Article comparisons, page type breakdowns, exact case-sensitive token sequences, four-token scores, snippet rates and development results are descriptive. Four-token F1 uses the harmonic mean of mean precision and mean recall, omitting empty predictions from mean precision. Average each page's fraction of matching required or unwanted lowercase substrings over pages with labels for that side. Preserve the input and label identities, reader versions, executable hash, page counts, statuses and output digests. Replaying a binary checks actual outputs. Offline verification checks recorded counts and calculations only.
