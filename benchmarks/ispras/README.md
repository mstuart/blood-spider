# Russian news pages from 105 sites

The [screen](screen.py) selected **625 of 722 pages** from the Russian ISPRAS news extraction dataset. The earlier collection inventory has 14,308 records. None of the selected sites matched that inventory under the [registered rules](PROTOCOL.md). The inventory covers only the earlier comparisons. It cannot rule out shared templates or overlap with other projects' training and test data.

[Compare the five readers](RESULTS.md) or [replay the first measurement](EXPERIMENT.md).

## What the screen kept

The selected pages contain 122,349 reference words and 65,100,985 bytes of UTF-8 HTML. The largest page is 450,091 bytes. Each of the 105 sites contributes between one and ten pages. Forty-one sites contribute one page each, and forty contribute ten each. The primary comparison weights sites equally.

Of the 97 excluded pages, some failed several tests. The [manifest](manifest.json) records every reason per anonymous ID.

| Exclusion | Pages flagged |
| --- | ---: |
| Fewer than 36 reference words | 28 |
| Missing or conflicting site | 21 |
| Same URL as another candidate after normalization | 20 |
| Site in an earlier collection | 20 |
| Repeated phrases across candidates | 8 |
| Missing body annotation | 6 |
| Repeated reference across candidates | 4 |
| Reference poorly supported by the page | 2 |

The [archive checks and label definitions](CLARIFICATIONS.md) explain how to recover the original body annotations. Use the original Russian news **extraction** file. The news list file has the same name. Keep the HTML, labels, URLs, predictions and annotator details out of Git.

## Reproduce the selection

Follow [the publisher setup](../publishers/README.md#reproduce-the-selection) through the archive download. It defines `archive`, `work`, `py` and the earlier collection paths. Download the Russian file twice into a new private directory outside the checkout. Compare both copies and check the published SHA-256 before parsing.

```sh
r=benchmarks/ispras
url=https://nextcloud.ispras.ru/index.php/s/fHgbox8mZYkQkew/download
curl -fsSL "$url" -o "$work/russian.json"
curl -fsSL "$url" -o "$work/repeat.json"
cmp "$work/russian.json" "$work/repeat.json"
sha256sum "$work/russian.json"
```

Disable network access. The following commands run only the selection tests and the screen. The screen checks both archive digests and considers the excluded pages from the earlier collections as well.

```sh
"$py" -I -B "$r/test.py"
"$py" -I -B "$r/screen.py" \
  --source "$work/russian.json" --publishers "$archive" \
  --full "$work/regions.jsonl.gz" --webmain "$work/webmain.jsonl" \
  --archive "$work/waddle.tar.gz" --wcxb "$work/wcxb" \
  --articles "$articles" --snippets "$snippets" \
  --readability "$readability" --dragnet "$dragnet" \
  --output "$work/ispras.json"
cmp "$work/ispras.json" "$r/manifest.json"
python3 -I -B -S "$r/compare.py" --select
```

Each retained record has five digests followed by the number of reference words and the byte size of the HTML. The first digest identifies the site. Both HTML digests must match. The remaining digests identify the joined body text and the token sequence. Use [the experiment guide](EXPERIMENT.md) to check the official executables and reproduce the reader comparison.

Data from Varlamov et al., [A Dataset for Information Extraction from News Web Pages](https://doi.org/10.1109/ISPRAS57371.2022.10076872), 2022.
