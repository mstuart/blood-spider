# Russian-language article bodies on unfamiliar sites

Can a reader recover the article text without its headline, captions and surrounding page? Use the Russian-language [ISPRAS news extraction dataset](https://github.com/ispras/news-page-dataset/tree/fc8a98ffe2454bfcb8c58e44cfce69f4132cd39c) and its [annotation guidelines](https://github.com/ispras/news-page-dataset/blob/fc8a98ffe2454bfcb8c58e44cfce69f4132cd39c/MANIFEST.md). We wrote this plan after reading the documentation and checking the response headers, before downloading the data, counting eligible pages or observing any reader output. The new Spider prose reader has already been developed using [another article collection](../publishers/RESULTS.md).

## Pin the input

Use the [Russian news extraction download](https://nextcloud.ispras.ru/index.php/s/fHgbox8mZYkQkew/download). The expected filename is `russian.json` and the expected size is 186,622,332 bytes. The repository links a different file with the same name for lists. Exclude that file and all translated and MHTML versions. Require two matching SHA-256 downloads before parsing. Record the digest, HTTP metadata and retrieval time. If the inventory or schema differs from the documentation, record the difference before scoring.

Parse the JSON array strictly. Use the original `html` field and its UTF-8 representation for all readers. Never execute page scripts or fetch resources. Use `labels` entries for the body category `Текст` only, ignoring case and surrounding whitespace. Inspect the label vocabulary and schema separately before screening. If the stored name differs, document the mapping to the guideline before selecting any pages.

Use nonempty label text in document order by numeric global start offset. Drop duplicate identical spans. Join disjoint spans with a newline. Exclude an article with missing, invalid or conflicting body spans. Record any ambiguity in the format and publish a clarification before selection. Exclude pages without a reference, invalid or unparseable HTML, and references with fewer than 36 tokens. Use the [earlier word tokenizer](../webmain/run.py). Remove head, script, style, noscript and template text for the input check. Require page text to contain at least 80% of the reference words and 50% of its consecutive four-word sequences by multiset overlap.

## Screen for familiar sites

Use the original URL plus absolute canonical and Open Graph URLs with the same [site rules](../wcxb/audit.py) and [overlap test](../daniel/audit_sites.py) as the [publisher study](../publishers/PROTOCOL.md). Require a usable original URL and one unambiguous registrable site. Screen all earlier records, including excluded pages, from the 13,884-record publisher inventory and the 424 publisher candidates. Use normalized URLs, sites, raw HTML digests, tokenized references and page text. Also check candidates against one another. Exclude sites implicated in earlier overlap and both records of an internal duplicate. Keep other articles from a retained site together for scoring.

Run selection twice and compare exact manifests. Publish the input pin, protocol, counts, digests and exclusion reasons before scoring. Keep all raw articles, labels, predictions, individual URLs and annotator details out of Git. Keep a small cohort as selected. If no sites qualify, report that outcome.

## Freeze and compare

Use the official Spider 0.39.0 and 0.38.0 Linux x86-64 releases, after checking their archived checksums and binary versions. Freeze the executable and evaluator digests, reader flags and Python dependencies before the first measurement. Run offline. Use the same 4 MiB saved-file option for both releases. Keep larger files in the denominator and count size rejections. Allow 30 seconds per call. Score every failure, timeout and empty result as zero. Never replace a failed page.

The primary comparison uses Spider 0.39 `prose INPUT --large-file` and Trafilatura 2.4.0 `extract` with text output and comments disabled. Keep other settings at their defaults. Compare Spider 0.38 `article INPUT --large-file --text` separately. Also report both Markdown readers using `prose INPUT --large-file --markdown` and Trafilatura Markdown output with comments disabled, projected to text with the [same Markdown parser](../webmain/run.py).

Use multiset word F1 and overlapping four-word F1. For the primary estimate subtract Trafilatura text word F1 from Spider prose text word F1 on each page. Average differences within each site, then give each site equal weight. For the paired 95% interval, resample the sorted site means with replacement, drawing the site count 10,000 times with Python `random.Random(4101).choices`. Use sorted bootstrap means 250 and 9,750 counting from one. Include page and site means, wins, losses, ties and statuses per reader. Report all secondary comparisons as exploratory.

Publish the first complete counts and output hashes before inspecting errors or adjusting the readers. Disclose interruptions and departures. This evaluates one language and task with a limited history of previous sites. Annotation disagreement, template sharing and unknown overlap with third-party development data can affect the result. Later changes evaluated on these pages are development results.
