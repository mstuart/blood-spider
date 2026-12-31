# WCXB article protocol

Use Murrough Foley's [WCXB](https://github.com/Murrough-Foley/web-content-extraction-benchmark/tree/c039d5ee9f5a3a984a0e167e63aacd04e76e78a9), © 2026 Murrough Foley, under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). This comparison selects a subset, hashes identifiers and labels, and leaves the article references unchanged. The [paper](https://arxiv.org/abs/2605.21097) and [annotation description](https://github.com/Murrough-Foley/web-content-extraction-benchmark/blob/c039d5ee9f5a3a984a0e167e63aacd04e76e78a9/README.md#annotation-methodology) describe model-assisted labeling with human review. Low-scoring cases for some existing extractors received additional review, which can favor familiar systems.

## Lock the sample before running readers

Read the split and numeric stem together. The upstream test and development splits share 139 file stems and 139 byte-identical HTML inputs. The root metadata table has 1,869 keys for 2,008 pairs. Use the page type in each ground-truth JSON instead. The [source reader](source.py) reads pinned Git blobs without executing upstream code.

Take all 257 test files labeled `article`. Remove missing domains, empty references, and matches against any of the 1,497 WCXB development pages, 181 Scrapinghub articles, 1,018 Trafilatura pages, 134 Readeck fixtures, and all 500 Dragnet pages including earlier exclusions. Check for duplicate pages across all 511 WCXB test records as well.

- Compare decoded input hashes and normalized URL keys. Use source URLs, canonical links, and Open Graph URLs. Ignore query, fragment, port, scheme, trailing slashes, and the leading `www.`. Case-fold decoded paths.
- Match exact text after NFKC, case folding, and Unicode word tokenization. Search each test article reference's distinct nonoverlapping 12-word sequences at every offset in other references and page text, excluding script, style, noscript and template elements. Flag matches of at least three phrases covering at least half the sampled phrases.
- Exclude all development and prior domain overlaps. Group subdomains with Courlan 1.5.0's bundled ICANN public suffix rules. When an earlier source URL is missing, treat domains linked at least twice from that page as possible sources. This can exclude unrelated sites. An alternate domain, revised content, or a shared template can escape detection.

## Frozen membership

The manifest keeps **150 articles on 143 domains**. Of the 257 labeled test articles, 79 matched a development input byte for byte, 2 more matched a normalized development URL, 25 more shared a development domain, and 1 had an empty reference. All other flags overlapped these exclusions, including 28 earlier domain matches and 4 Dragnet domain matches. None of the retained pages matched earlier input, URL, domain or text checks.

The [manifest](manifest.json) SHA-256 is `dd137847bf69ef371faebb130f45a6c1f9103859120596ece5c3cf3cf6c29fe1`. Its `matches` counts overlap. The `exclusions` counts use the first applicable reason per page. Each retained row records a domain digest, uncompressed HTML digest, full JSON label digest, article text digest, and lowercase word count. The `membership.selected(repo)` helper verifies the file and yields the test ID, domain digest, reference text, and raw HTML bytes in that order.

## Reproduce the eligibility check

Run with Git and CPython 3.12 from the repository root. Set `articles`, `snippets`, `readability`, and `dragnet` to the four paths used by the [0.13 overlap check](../unseen/README.md#repeat-the-overlap-audit).

```sh
work=$(mktemp -d)
git init -q --bare "$work/wcxb"
git -C "$work/wcxb" fetch --depth 1 https://github.com/Murrough-Foley/web-content-extraction-benchmark.git c039d5ee9f5a3a984a0e167e63aacd04e76e78a9
python3.12 -m venv "$work/venv"
py="$work/venv/bin/python"
"$py" -m pip install -r benchmarks/articles/requirements.txt
"$py" -I -B benchmarks/wcxb/audit.py --benchmarks benchmarks --wcxb "$work/wcxb" \
  --dragnet "$dragnet" --articles "$articles" --snippets "$snippets" \
  --readability "$readability" --output "$work/manifest.json"
cmp benchmarks/wcxb/manifest.json "$work/manifest.json"
python3 -I -B benchmarks/wcxb/membership.py "$work/wcxb"
```

## Scoring rules fixed before the run

We fixed the native build, previous release build, dependency versions, scorer, and manifest before the first run. No WCXB page informed reader changes for this comparison. The runner prints results after all systems finish. All failures count, including abstentions and timeouts. Any later tuning turns the data into a regression set.

Use WCXB's [word F1](https://github.com/Murrough-Foley/web-content-extraction-benchmark/blob/c039d5ee9f5a3a984a0e167e63aacd04e76e78a9/evaluate.py) as the primary metric. Apply Python `re.findall(r"\w+", text.lower())` to both prediction and reference, count multiset overlap, compute precision, recall, and F1 on each page, then average each metric separately. Give empty predictions and failures zero on all three metrics. Include exact token matches and empty page counts. Word F1 ignores order. For each page, also measure the fraction of required snippets present and the fraction of unwanted snippets present. Match lowercase substrings without whitespace changes. Average each fraction over pages, giving each page equal weight. Report Spider's existing four-token article F1 separately for continuity. Its precision average omits empty predictions.

Use one fresh `article FILE --text` process per page and Spider version, with the established 30-second timeout. Pass the same decoded HTML to Trafilatura 2.4.0 with comments disabled. Prevent fetching or rendering. Report paired 95% bootstrap intervals for differences in primary F1 by resampling registrable domains with replacement, 10,000 draws, seed 1400. Keep all pages of each sampled domain, preserving repetition. Store version and executable hashes, page counts, statuses, and output hashes. Omit raw pages and text.

This filtered, article-only score does not compare directly with published WCXB leaderboard figures. It does not measure rejection of non-articles or establish generalization to every site.
