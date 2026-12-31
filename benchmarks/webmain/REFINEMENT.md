# Inspect the five changed Markdown results

Spider 0.26.0 recovered two pages with deeply nested formatting. It also kept references in an article footer, isolated one story among links and removed repeated product listings from a description. The other 171 main content results matched 0.25.0. The full Markdown and article readers returned the same results on every page.

## Compare the same 176 pages

These are [development pages](README.md). We used the misses to choose the filters. Trafilatura 2.4 retained a small lead in mean word F1 on Markdown. The paired intervals include zero. This comparison cannot establish a ranking for unfamiliar sites.

| Markdown mode | Word F1 | Four-token F1 | Errors |
| --- | ---: | ---: | ---: |
| Spider 0.25 with `--main` | 0.8257 | 0.8074 | 3 |
| Spider 0.26 with `--main` | 0.8457 | 0.8271 | 1 |
| Spider 0.26 with `--main --large-file` | 0.8513 | 0.8328 | 0 |
| Trafilatura 2.4 | 0.8532 | 0.8324 | 0 |

One page exceeds 2 MiB. Pass `--large-file` when converting a saved HTML file up to 4 MiB. The flag leaves network and batch limits unchanged.

## Check where the extra text came from

The first column gives the initial characters of each page ID digest in [the measurement archive](refinement.json). The scores below use `--main` and the default input limit.

| ID | 0.25 | 0.26 | What changed |
| --- | ---: | ---: | --- |
| `0eeb18` | 0.4267 | 0.9268 | One substantial article surrounded by links |
| `156340` | 0.0000 | 0.9830 | Repeated layout containers |
| `2336be` | 0.8289 | 0.9665 | Bibliography in the article footer |
| `9ad63c` | 0.0000 | 0.9955 | Deeply nested font and span elements |
| `c5315c` | 0.0406 | 0.9432 | Product grids inside the description |

Text overlap cannot tell whether code still runs or a table kept its columns. If the links themselves matter, compare with the full conversion. On two pages the filtered conversion scored below the full one.

## Replay the outputs

Check the archived counts and score changes offline.

```sh
python3 -I -B benchmarks/webmain/refinement.py --verify
```

For a live replay use the [pinned environment and corpus](MEASUREMENT.md#reproduce-the-measurement) and [Spider 0.26.0](https://github.com/mstuart/blood-spider/releases/tag/v0.26.0).

```sh
"$py" -I -B benchmarks/webmain/refinement.py --replay ./spider --corpus "$work/webmain.jsonl"
```

The runner checks all five modes against the [0.25 measurement](DEVELOPMENT.md) and the [first comparison](RESULTS.md). It stores only the changed results. Replace `--replay` with `--diagnose` to inspect a different build.
