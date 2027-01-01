# Does a block belong in the article?

Protocol 1 fixes the [fixtures](fixtures.py) and [scoring rules](run.py) before the first comparison. Commit both before running a reader. Keep all cases and both peer configurations when reporting results. Give any change to the fixtures or scoring a new protocol version.

## Matched pages

Three original stories each contain a heading and four paragraphs. Between the second and third paragraphs, a walking guide lists five linked landmarks, a greenhouse tutorial shows a Python function with numbered lines, or a school harvest report shows four linked growers and their deliveries.

Each story has 16 layouts. Cross four containers (`article`, `main`, a schema.org `articleBody` and `article > .markdown-body`) with two header menus (3 or 24 links) and two placements. In each pair the block appears directly in the article or inside an `aside.related-content` headed “Related content”. Everything else stays fixed. All content is visible. No links are fetched.

The reference comes from the original story, source lines, labels and values. It includes the headline and paragraphs on all 48 pages. Only the 24 body pages include the block. Menus, panel headings, line numbers and their links are outside the reference. The runner pins the ordered inputs and references together by SHA-256. Tests independently check the rendered HTML against the references.

## Scoring

Render all Markdown with markdown-it-py in CommonMark mode with tables enabled. Extract text and anchors through lxml, omitting script, style, template and noscript elements. Use the [WebMainBench tokenizer](../webmain/run.py) with Unicode normalization and case folding.

- **Coverage** counts pages with any rendered words. Mean word F1 weights each page equally. A page scores twice the multiset word overlap divided by the total reference and output word counts. Blanks and page errors score zero and stay in the denominator. Ordered article matches require the entire word sequence.
- **Body retention** requires every block word with its original multiplicity or more. Exact block order also requires one contiguous copy with no duplicate target words beyond the reference. An intact block moved elsewhere can still match this measure. Ordered article matches detect that move.
- **Links** count distinct expected pairs of visible label and destination, with whitespace collapsed in labels. There are 40 list links and 32 table links across body pages. A duplicated link earns credit once. The source listing has no content links.
- **False inclusions** count related pages with any target word or target link destination. Block words never occur in the surrounding article or menu. False links count matching pairs on these pages separately. A clean control requires the full article in order and no leaked block. A blank cannot pass. A stray panel heading alone hurts word F1 and fails the clean check.

Report the overall and per-story counts, keeping false inclusions separate from retention. Word order does not establish working code, indentation, table geometry or list formatting. These repeated layouts diagnose specific behaviors. They cannot estimate performance on independent sites.

## Which reader kept the block in the right place?

The [original run](placement52.json) and the [0.54 supplement](titles54.json) use the same 48 pages. Every reader returned words on every page. None included a related panel or its links. The complete article measure includes the headline, which Spider omits by default.

| Reader | Complete article in order / 48 | Exact body block / 24 | Correct links / 72 | Word F1 |
| --- | ---: | ---: | ---: | ---: |
| Spider 0.50 | 0 | 4 | 18 | 0.9500 |
| Spider 0.52 | 0 | 12 | 18 | 0.9579 |
| Spider 0.54 | 0 | 24 | 72 | 0.9749 |
| Spider 0.54 with `--include-title` | 48 | 24 | 72 | 1.0000 |
| Trafilatura 2.4.0 | 32 | 8 | 0 | 0.9860 |
| Trafilatura 2.4.0 with links | 32 | 8 | 32 | 0.9860 |

Use `spider prose story.html --markdown --include-title` when your reference includes a headline. The flag added just the expected title to the 0.54 result on all 48 pages. Both Spider settings kept the same links and block order. Trafilatura scored higher on word overlap than Spider's default, even though the default preserved more exact blocks.

These are variations on three authored stories. We used their structure to develop the reader. The results test placement under controlled changes and give no estimate of accuracy on a new site. See the [mixed pages](../reader_throughput/) for a broader comparison.

## Run and check

Use Python 3.12 from the repository root. The synthetic tests and verification run offline with the standard library.

```sh
g=benchmarks/block_placement
python3 -IBS "$g/test.py"
python3 -IBS "$g/run.py" --verify report.json
```

For a new report use a fresh path and set `py` to a local interpreter with the [reader benchmark dependencies](../reader_throughput/#repeat-or-check-a-run). Keep network access disabled. Each Spider executable receives the same batch via `batch prose --markdown --large-file`. Trafilatura 2.4.0 receives the same HTML strings with Markdown output and comments disabled, first with default link handling and then with `include_links=True`. Malformed batches, timeouts and uncaught exceptions stop the run.

```sh
"$py" -IB "$g/test.py"
"$py" -IB "$g/run.py" --before ./spider-before --spider ./spider --run report.json
"$py" -IB "$g/run.py" --before ./spider-before --spider ./spider --replay report.json
```

Verification regenerates the fixtures, checks source and Markdown hashes, validates reply identities and recalculates scores from saved text and link evidence. A checksum detects changes but cannot authenticate a report. Replay repeats extraction and Markdown parsing, checking both binary identities, package versions and every result.

## What changes with the headline included?

The [supplemental runner](titles.py) sends all 48 pages to one Spider binary twice. The first batch uses `batch prose --markdown --large-file`. The second appends `--include-title`. Both use the original protocol 1 labels, which already include the headline. The report preserves each mode’s Markdown, replies and scores. It also lists the pages where the only change was adding `# `, the exact headline and two newlines before an unchanged body with at least one rendered word.

The comparison reuses both Trafilatura configurations from [the Spider 0.50 and 0.52 report](placement52.json). Each run, verification and replay checks the pinned report digest and recalculates the peer scores from that archive. Only the Spider batches run again during replay. The supplement records the runner digest, both command lines and the shared binary hash.

From the repository root, choose an unused output path. Measurement and replay need the Markdown parser dependencies listed above. Tests simulate both Spider batches and use only the standard library.

```sh
g=benchmarks/block_placement
python3 -IBS "$g/test_titles.py"
"$py" -IB "$g/titles.py" --spider ./spider --run titles.json
python3 -IBS "$g/titles.py" --verify titles.json
"$py" -IB "$g/titles.py" --spider ./spider --replay titles.json
```
