# Choose a reader for mixed pages

Use `spider markdown page.html --main` to keep a broad page region, especially when a discussion has several replies. Use `spider prose page.html --markdown` when you want an article without the surrounding page. If the page contains several independent records, select them directly.

## How much annotated text survived?

The [comparison](region56.json) includes 5,593 previously studied WebMainBench pages on 4,611 sites. The annotators selected regions that can extend beyond the body of a single article. Matching those regions rewards broad coverage. These scores do not predict accuracy on new sites.

| Reader | Word F1 by site | Four-token F1 by site | Word F1 by page | No tokens |
| --- | ---: | ---: | ---: | ---: |
| Spider 0.56 prose | 0.7096 | 0.6809 | 0.7083 | 295 |
| Spider 0.56 prose with title | 0.7107 | 0.6818 | 0.7094 | 295 |
| Spider 0.38 main text | 0.7992 | 0.7758 | 0.8010 | 0 |
| Trafilatura 2.4.0 | 0.8180 | 0.7907 | 0.8199 | 1 |

Trafilatura matched more of the reference on 3,301 pages than plain prose. Spider matched more on 1,705 and tied on 587. Adding `--include-title` to prose improved 403 page scores and hurt 37. Both prose modes returned 294 empty answers and reached an extraction limit on one page. The limit repeated three times per mode with each of the 0.56 and 0.58 executables. All 295 cases count as zero.

| Annotated layout | Pages | Prose | Prose with title | Main text | Trafilatura |
| --- | ---: | ---: | ---: | ---: | ---: |
| Conversational | 507 | 0.6312 | 0.6319 | 0.7381 | 0.6988 |
| Normal | 5,086 | 0.7171 | 0.7182 | 0.8052 | 0.8297 |

The second table gives equal weight to each site within the layout. Main text led on conversational pages. Trafilatura led on the larger normal group. A single reader choice can lose text even when the overall average improves.

## What changed in 0.60?

In the [0.60 replay](region60.json), one page changed in each mode. Deeply nested inline elements previously exceeded the reader's depth limit. Both modes now returned the 4,195 reference words on that page, including all 4,192 four-word sequences. The other 5,592 outputs and statuses stayed the same.

Across the same sites, prose reached 0.7098 word F1 and prose with a title reached 0.7109. Both still returned no text on 294 pages and both trailed the earlier main-text and Trafilatura runs. These are development results on previously inspected pages.

## Retry empty results in 0.61

The [0.61 comparison](region61.json) found one previously empty article inside a layout table. Both prose modes kept 6,044 words and 6,041 four-word sequences. All matched the reference. The other 5,592 outputs and statuses stayed the same.

The [mixed-page example](../../examples/README.md#read-a-mix-of-stories-and-tables) tries a second reader only if the first reader returns no prose. The [second pass](fallback61.json) ran `markdown --main --large-file` on all 293 empty results. It never retries a processing error or timeout. All other pages keep their original prose output.

| Reader | Word F1 by site | Four-token F1 by site | No tokens |
| --- | ---: | ---: | ---: |
| Spider 0.61 prose | 0.7101 | 0.6814 | 293 |
| Spider 0.61 prose with a title | 0.7111 | 0.6822 | 293 |
| Spider 0.61 prose, then main on empty | 0.7490 | 0.7190 | 0 |
| [Spider 0.61 main](../regions/main61.json) | 0.7992 | 0.7758 | 0 |
| Trafilatura 2.4.0, archived | 0.8180 | 0.7907 | 1 |

Using `markdown --main` on every page still scored higher than retrying empty results. The new run matched the [0.38 report](../regions/references.json) on all 5,593 output hashes, statuses, and counts. The archived Trafilatura run led by 0.0188 word F1.

Each retry improved word F1 from zero. Four retries found no additional matching four-word sequences. On 57 pages, word F1 stayed below 0.5. **Review the broader result** before importing it. The score rewards matching more of each annotated region, which can include menus or replies beyond the article. This experiment on known pages cannot tell you whether the fallback is safe for a new site.

## Check the results

The [protocol](PROTOCOL.md) fixes both modes, the input order and the [two earlier comparisons](../regions/). From the repository root, use the Python standard library to verify every recorded score.

```sh
d=benchmarks/prose_regions
python3 -IBS "$d/test_run.py"
python3 -IBS "$d/run.py" --verify "$d/region56.json"
python3 -IBS "$d/run.py" --verify "$d/region60.json"
```

For a new run, follow the [region study setup](../regions/README.md) for the complete licensed file and pinned Python packages. Set `FULL` to the path of `webmainbench.jsonl.gz`. Use `--measure` with a new path to compare another build. Use `--replay` to require that every output hash, status and count stays the same.

```sh
python3 -B "$d/run.py" --full "$FULL" --spider ./spider --measure local-readers.json
python3 -B "$d/run.py" --full "$FULL" --spider ./spider --replay "$d/region61.json"
python3 -B "$d/fallback.py" --full "$FULL" --spider ./spider --prose local-readers.json --measure local-retries.json
python3 -B benchmarks/regions/development.py --full "$FULL" --spider ./spider --run local-main.json
```

To check the saved counts and the retry set without the dataset, run these commands from the repository root. A fresh measurement requires the same executable for both passes.

```sh
d=benchmarks/prose_regions
python3 -IBS "$d/run.py" --verify "$d/region61.json"
python3 -IBS "$d/fallback.py" --verify "$d/fallback61.json" --prose "$d/region61.json"
r=benchmarks/regions
python3 -IBS "$r/compare_development.py" "$r/references.json" "$r/main61.json"
```
