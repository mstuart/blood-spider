# Historical news extraction study

**Trafilatura recovered more of the marked article body.** Across 214 sites, Spider 0.58 scored 0.6495 word F1 and Trafilatura 2.4.0 scored 0.8956. Spider returned no text for 54 articles. Trafilatura returned no text for one. Neither reader timed out or reported an error.

## What did the readers recover?

The [screen](screen.py) retained 276 of 621 articles from L3S-GN1. It excluded 345, including 240 flagged for a previous site, 87 short references and 44 repeated addresses. Reasons overlap. We [fixed the readers and cohort](freeze.json) before measuring. Both ran offline on the same original HTML. Neither received a URL or the annotations.

| Reader | Site word F1 | Site four-token F1 | Page word F1 | Page four-token F1 | Empty |
| --- | ---: | ---: | ---: | ---: | ---: |
| Spider 0.58, prose Markdown | 0.6495 | 0.6452 | 0.6554 | 0.6512 | 54 |
| Trafilatura 2.4.0, Markdown without comments | 0.8956 | 0.8917 | 0.8931 | 0.8889 | 1 |

We averaged page scores within each site and gave every site the same weight. Empty answers counted as zero. Spider scored higher on 83 pages, lower on 185 and tied on eight for each metric. The [aggregate report](results.json) gives these paired differences.

| Site score, Spider minus Trafilatura | Difference | 95% paired bootstrap interval |
| --- | ---: | ---: |
| Word F1 | −0.2462 | −0.2982 to −0.1960 |
| Four-token F1 | −0.2465 | −0.2986 to −0.1961 |

The replay reproduced every status, count and output digest. We did not inspect the individual predictions to tune a reader. A match on this historical English news sample does not establish performance on current websites. The annotations focus on body text, so a useful headline can reduce precision.

## Check the research

The [protocol](PROTOCOL.md) explains the exclusions, reference text, scoring and limitations. The license permits research use only. The repository contains no dataset, article identifiers, addresses, article text or per-page predictions from this study.

Run the public checks from the repository root with Python 3.12. They verify the archived files and exercise scoring on synthetic examples. They cannot reconstruct individual scores without the private report.

```sh
d=benchmarks/legacy_news
python3 -IBS "$d/public.py"
python3 -IBS "$d/test_run.py"
```

For an independent research replay you need your own licensed copy of L3S-GN1 in the archive matching the source digest, the [earlier sources](../technical/PROTOCOL.md), the pinned [Python packages](../articles/requirements.txt), markdown-it-py 4.0.0 and mdurl 0.1.2. Use CPython 3.12.14 on x86-64 Linux. The freeze binds the exact local executable by SHA-256. A distribution or rebuilt CLI can have a different digest. For a new study, make a separate protocol and freeze the new binary before measuring.

Keep the local directory outside your checkout. Set the input paths for the two archives, the earlier inventories, the technical blobs and the matching executable. Run with network access disabled.

```sh
python3 -B "$d/test_corpus.py"
python3 -B "$d/test_screen.py"
python3 -B "$d/test_run.py" --markdown
python3 -B "$d/screen.py" --source "$SOURCE" --screen "$LOCAL/manifest.json" \
  --archive "$DANIEL" --articles "$ARTICLES" --snippets "$SNIPPETS" \
  --readability "$READABILITY" --dragnet "$DRAGNET" --wcxb "$WCXB" \
  --webmain "$WEBMAIN" --full "$FULL" --publishers "$PUBLISHERS" \
  --ispras "$ISPRAS" --blobs "$BLOBS"
python3 -B "$d/run.py" --select --manifest "$LOCAL/manifest.json" > "$LOCAL/check.json"
cmp "$LOCAL/check.json" "$d/freeze.json"
python3 -B "$d/run.py" --manifest "$LOCAL/manifest.json" --source "$SOURCE" \
  --binary "$BINARY" --measure "$LOCAL/report.json" > "$LOCAL/summary.json"
cmp "$LOCAL/summary.json" "$d/results.json"
python3 -B "$d/run.py" --manifest "$LOCAL/manifest.json" --verify "$LOCAL/report.json"
python3 -B "$d/run.py" --manifest "$LOCAL/manifest.json" --source "$SOURCE" \
  --binary "$BINARY" --replay "$LOCAL/report.json"
```

Christian Kohlschütter, Peter Fankhauser and Wolfgang Nejdl. [Boilerplate Detection using Shallow Text Features](https://doi.org/10.1145/1718487.1718542). WSDM 2010.
