# Read the multilingual article comparison

Start with the [first results](RESULTS.md) on 1,171 articles. We recorded the [eligibility rules](SELECTION.md) before filtering. We then [fixed the reader versions and scoring code](EXPERIMENT.md) before running the comparison. Use the steps below to check the selection separately. The [development replay](DEVELOPMENT.md) shows how later changes affected the same pages.

## Where the labels come from

Barbaresi and Lejeune describe manually curated clean versions and original HTML from 2011–2012 in [section 2.2 of their 2020 paper](https://aclanthology.org/2020.wac-1.2.pdf). Bournonville and colleagues identify the [public DAnIEL v2.1 directory](https://github.com/rundimeco/waddle/tree/be875ce12ad9e23ef68ef7f3b0605db6d06bcdb1/corpora/Corpus_daniel_v2.1) in [their 2025 study](https://dias.users.greyc.fr/publications/sigir2025.pdf). The [Waddle documentation](https://github.com/rundimeco/waddle/blob/be875ce12ad9e23ef68ef7f3b0605db6d06bcdb1/readme.md) distinguishes original pages, system outputs and reference cleanings. This audit uses only the source files, reference cleanings and language map.

The 2020 paper describes 1,694 documents. The pinned snapshot contains 1,689 HTML files, 2,120 references and 2,089 language entries. Every HTML file has a reference and a language. We ignored the extra entries. The snapshot has one more Chinese and one fewer English page than the 2025 paper reports. We used its language map unchanged. One reference contained an entire HTML page. Some had malformed paragraph tags. The audit checks syntax and whether the input supports the reference. It cannot certify completeness, the individual annotators, or every language label.

The Waddle repository carries a [GPLv3 license](https://github.com/rundimeco/waddle/blob/be875ce12ad9e23ef68ef7f3b0605db6d06bcdb1/LICENSE). We found no separate grant for republication of the third-party news pages. Keep the original archive and its contents outside this repository. Only digests, counts, language labels and exclusion reasons appear in the [manifest](manifest.json).

## What survived

The audit retained **1,171 pages from 385 sites**. Reference lengths range from 39 to 6,196 tokens with a median of 348. Two sites alone supplied 173 pages. The proposal gives sites equal weight to reduce the influence of prolific publishers.

| Source language label | HTML files | Retained pages | Retained sites |
| --- | ---: | ---: | ---: |
| Chinese | 401 | 273 | 76 |
| English | 475 | 243 | 155 |
| Greek | 273 | 260 | 18 |
| Polish | 274 | 159 | 33 |
| Russian | 266 | 236 | 103 |
| Total | 1,689 | 1,171 | 385 |

We excluded 518 pages. Reasons overlap. A total of 290 pages shared a site with an earlier corpus. Within DAnIEL, 199 shared substantial phrases, 53 repeated a filename identifier, 36 shared a normalized reference and four had identical HTML. Another 39 had malformed references, 29 had low text overlap with their own source, 14 had missing or conflicting site information, and two had short references. All HTML inputs participated in the overlap audit. The reference text checks only use labels that parse.

We also considered [CleanEval](https://sigwac.org.uk/cleaneval/). Its [annotation instructions](https://sigwac.org.uk/cleaneval/annotation_guidelines.html) target arbitrary web pages for linguistic processing. DAnIEL covers five languages and targets the news genre of the article reader.

## Reproduce the audit

Run the fast checks from the repository root with Python 3.12. Neither needs a reader, third-party package, network or source corpus.

```sh
python3 -I -B benchmarks/daniel/test.py
python3 -I -B benchmarks/daniel/verify.py
```

To verify the HTML and reference hashes too, obtain the pinned public archive outside the checkout. The observed download was 37,098,849 bytes with SHA-256 `4a4a605069546c5a9a3e295b2861f64e88d925c21dabdd9f3ae911c6fef2bb44`. GitHub can regenerate compressed archives. The verifier checks the names and SHA-256 digests of all 3,810 regular files under the corpus directory without unpacking them to disk.

```sh
work=$(mktemp -d)
rev=be875ce12ad9e23ef68ef7f3b0605db6d06bcdb1
curl -fsSL "https://codeload.github.com/rundimeco/waddle/tar.gz/$rev" -o "$work/waddle.tar.gz"
python3 -I -B benchmarks/daniel/verify.py --archive "$work/waddle.tar.gz"
```

For the full site and text overlap audit use the [earlier setup](../webmain/README.md#repeat-the-selection) with the same Python 3.12 environment, pinned corpora and path variables. Keep `$work/waddle.tar.gz` available in the same external directory. The earlier setup supplies the pinned packages and input paths. Do not run any reader. The audit uses Trafilatura utilities only to decode saved data from its older corpus.

```sh
"$py" -I -B benchmarks/daniel/audit_sites.py --archive "$work/waddle.tar.gz" \
  --articles "$articles" --snippets "$snippets" --readability "$readability" \
  --dragnet "$dragnet" --wcxb "$work/wcxb" --webmain "$work/webmain.jsonl" \
  --output "$work/daniel.json"
cmp "$work/daniel.json" benchmarks/daniel/manifest.json
```

The manifest maps the SHA-256 of each complete filename to its row or exclusion reasons. The canonical commitment hashes the retained mapping encoded with Python's `json.dumps` with sorted keys and compact separators. The retained mapping has SHA-256 `8d56f17025f1c52074aeb1008b9738232bf414a2a33cdb9adb65f382299a2fa2`. The full audit compares the original 1,333 inputs, 500 Dragnet pages, all 2,008 WCXB files and all 545 pages of WebMainBench's Markdown subset. It uses the source hostname in each filename and declared site metadata. It cannot rule out mirrors on different domains, translations, short excerpts, rewritten text, shared themes or use of this public material by other projects. The pages predate modern web layouts and concentrate on news. The design tests generalization within this historical sample.
