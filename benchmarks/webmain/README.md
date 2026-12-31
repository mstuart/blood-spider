# Measure main content on mixed web pages

Read the [collection comparison on all 388 known pages](LISTINGS.md) to check how archive extraction changed between 0.31 and 0.32.

A reader that finds paragraphs in a news story can miss code, equations or table cells in a reference page. This comparison uses the 545-page Markdown subset of [OpenDataLab's WebMainBench](https://huggingface.co/datasets/opendatalab/WebMainBench/tree/5da0972e9b58d0c7891ae75053ced97c268f52e3), released under [Apache 2.0](https://www.apache.org/licenses/LICENSE-2.0). See [the paper](https://arxiv.org/abs/2511.23119) for the original annotation and evaluation methods. We publish digests and aggregate counts. The source HTML and reference documents stay outside this repository.

The source has a manually calibrated Markdown reference for each page. All 545 style labels are empty. Treat all pages as mixed content. The labels cannot establish which pages are articles. The dataset includes English, Chinese and pages with no language label. The source metadata can assign a page to several content categories.

Read the [first comparison on the 212 reserved pages](PROSPECTIVE_RESULTS.md) and the [protocol fixed before that run](PROSPECTIVE.md). We now use those pages for development.

[Compare the 0.29 results with 0.28](STRUCTURE.md) on the same 388 pages.

[Inspect the effect of filtering side columns in 0.30](COLUMNS.md).

## Select sites before measuring readers

Pin the source file and check all 545 records. Run the overlap audit without executing any reader or page scripts. Compare against the 1,333 earlier reader fixtures, 500 Dragnet inputs, and all 2,008 WCXB entries, including unused and overlapping pages.

- Check HTML and normalized reference digests, normalized page addresses, the original and declared canonical or Open Graph sites, and repeated twelve-word sequences. The site checks use Courlan's bundled public suffix rules. When a prior input has no source URL, also count sites linked at least twice.
- As in the [earlier audit](../reserved/), require at least three matching reference sequences covering at least half the sampled distinct sequences. Check nonoverlapping sequences from each candidate against sliding sequences from earlier page text and references. Check duplicates within the new source too. Multiple distinct pages from one new site can stay together.
- Exclude a site if any of its pages fails an overlap check or has an empty reference or ambiguous site. Split eligible sites using the first hex digit of SHA-256 of `spider/webmain/1/` followed by the lowercase hex site digest. Digits 0 through 7 go to development. Keep 8 through f in reserve.
- This process can miss a translated copy or a syndicated story. It can also exclude unrelated pages from the same site. Other extractors may have seen these inputs before.

The audit kept **176 development pages on 158 sites** and **212 reserved pages on 147 other sites**. The remaining 157 entries triggered an exclusion or shared a site with one. The [manifest](manifest.json) stores the page ID digest and, in order, site, HTML and Markdown digests. The [runner](run.py) accepts development IDs only.

## Repeat the selection

Use Git and Python 3.12. Follow the [WCXB setup](../wcxb/PROTOCOL.md#reproduce-the-eligibility-check) for the five earlier data sources and pinned Python environment. From this repository's root, run the following commands.

```sh
curl -fsSL https://huggingface.co/datasets/opendatalab/WebMainBench/resolve/5da0972e9b58d0c7891ae75053ced97c268f52e3/WebMainBench_545.jsonl -o "$work/webmain.jsonl"
"$py" -I -B benchmarks/webmain/select_pages.py --corpus "$work/webmain.jsonl" \
  --articles "$articles" --snippets "$snippets" --readability "$readability" \
  --dragnet "$dragnet" --wcxb "$work/wcxb" --output "$work/sites.json"
cmp "$work/sites.json" benchmarks/webmain/manifest.json
```
