# What did Spider recover on the same 5,593 pages?

Spider 0.37 returned text on every page. Compared with the [first 0.33 run](RESULTS.md), word F1 and four-token F1 both improved on 136 pages and tied on the other 5,457. The reader still trailed Trafilatura by 0.0203 in site-averaged word F1.

These are development results. We inspected errors and changed the reader. Use the [original comparison](RESULTS.md) to judge the earlier version on unfamiliar sites.

## Compare the two changes

Each of the 4,611 sites gets the same weight. Higher F1 means the reader kept more reference text, removed more unrelated text or did both. The last column counts pages with no prediction tokens, including errors.

| Reader | Word F1 | Four-token F1 | No tokens |
| --- | ---: | ---: | ---: |
| [Spider 0.33](results.json) | 0.794663 | 0.771307 | 6 |
| [First 0.37 prototype](prototype.json) | 0.797721 | 0.774317 | 0 |
| [Spider 0.37](layouts.json) | 0.797686 | 0.774293 | 0 |
| [Trafilatura 2.4](results.json) | 0.818034 | 0.790726 | 1 |

The first prototype flattened redundant wrappers on deep pages, recovered main content from misplaced landmarks and removed more unrelated links. Word F1 rose on 135 pages and fell on two. A slideshow lost its introduction. A discussion page still omitted the thread and lost additional words when the reader removed its menu.

The second change kept the introduction by choosing the article before pruning menus. It also distinguished a standalone discussion from comments attached to a story. The mean score fell slightly from the prototype. We kept the second change because it restored the missing passages and avoided either page-level F1 regression against 0.33.

## Look beyond the mean

The release gained 10,023 individual word matches on seven pages. Seven other pages lost 43 matches in total. All seven lost more unmatched words than matched ones. Even when F1 rises, a missing word can matter for a name or price. Four-token matches rose by 10,017 on seven pages and fell on none. These counts measure overlap and cannot tell whether two identical words came from the same passage.

Against Trafilatura, the release had higher word F1 on 1,746 pages, lower F1 on 3,615 and equal F1 on 232. Review a sample from each layout before indexing a site. For link lists, tables or a long discussion, compare [main and full Markdown](../../docs/query.md#keep-the-main-content).

## Check the earlier collections

The [388-page development replay](../webmain/layouts37.json) changed six Markdown outputs compared with the [previous report](../webmain/panels.json). All six improved in word F1 without losing word or four-token matches. Page-averaged word F1 went from 0.8580 to 0.8581 on the first 176 pages and from 0.8594 to 0.8596 on the other 212. Article text stayed identical on all 388. The [1,171 news-page results](../daniel/PREVIEWS.md) also matched the previous report.

## Reproduce the comparison

Run these checks from the repository root. They recompute the summaries from the original results and changed rows. They need no page downloads.

```sh
r=benchmarks/regions
python3 -I -B "$r/test_development.py"
python3 -I -B "$r/development.py" --verify "$r/prototype.json"
python3 -I -B "$r/development.py" --verify "$r/layouts.json"
python3 -I -B benchmarks/webmain/followup.py --verify benchmarks/webmain/layouts37.json
```

For an output check, follow the [environment and input setup](EXPERIMENT.md#prepare-the-environment). Use the 0.37 executable and the full compressed source. Run offline. Both 0.37 builds report the same version. Each JSON report identifies the exact measured binary by SHA-256. The replay compares statuses, token counts, matches and output digests on every page. The two earlier readers use their saved predictions throughout.

```sh
"$py" -I -B "$r/development.py" --replay "$r/layouts.json" \
  --full "$work/regions.jsonl.gz" --spider ./spider
"$py" -I -B benchmarks/webmain/followup.py --replay benchmarks/webmain/layouts37.json \
  --corpus "$work/webmain.jsonl" --spider ./spider
```

To evaluate another build, replace `--replay "$r/layouts.json"` with `--run "$work/new-report.json"`. Choose a new output path. The command keeps only counts and digests for changed predictions and a commitment to every row.
