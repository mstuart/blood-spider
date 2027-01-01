# Check prose extraction from postback forms

Use [run.py](run.py) to compare two Spider builds and Trafilatura 2.4.0 on 26 generated HTML pages. The pages reuse one story about a mill so you can see how changes to the markup affect the extracted text.

## What changed in 0.61?

The [saved comparison](results.json) checks the words of the entire returned story. Spider 0.60 matched one of six readable pages. Spider 0.61 matched all six. Trafilatura 2.4.0 matched three. Both Spider versions returned empty answers on all 20 controls. Trafilatura returned text on all 20. These controls ask whether Spider followed its rule for leaving ambiguous forms alone. They don't establish that every reader should discard the same text.

On [5,593 development pages](../prose_regions/README.md#retry-empty-results-in-061), one previously empty page gained 6,044 of its 6,070 reference words. All 6,044 returned words matched the reference. Trafilatura matched 6,058 on that page.

## Verify a report

From this directory, use Python 3.10 or later. Verification needs only the standard library.

```sh
python3 -IBS run.py --verify results.json
```

The verifier regenerates the HTML, checks the input hashes and CLI responses, and recomputes the counts from the saved text. It also checks a SHA-256 digest of the report. This detects accidental changes. To confirm which binaries produced the output, rerun the readers and compare the recorded versions, binary hashes, and output text.

## Run the comparison

Use a Python environment with `trafilatura==2.4.0` installed. Replace the two executable paths and choose an unused output path.

```sh
python3 -IB run.py --before /path/to/previous/spider --spider /path/to/current/spider --output local.json
python3 -IBS run.py --verify local.json
```

Each reader gets the same HTML. The runner calls `spider prose FILE` for plain text and `trafilatura.extract(html, include_comments=False)`. It runs the readers sequentially without fetching pages. Both commands print the same summary for a valid report.

## Interpret the counts

- `exact` counts readable pages whose case-folded words match all three paragraphs in order. The comparison ignores punctuation and spacing. It penalizes missing, repeated, or extra words. One page has ordinary paragraphs inside a postback form. Five use table cells, including a nested table, a quotation, and inline formatting.
- `empty` counts empty answers on 20 separate controls. These include competing columns, interactive forms, data grids, hidden content, and navigation wrappers. Four cases put offscreen content, navigation, a switch, or a slider inside a paragraph or quotation. They check the text inside each block as well as its ancestors. Spider signals an empty answer with exit code 1 and empty output on both streams. Launch failures, timeouts, diagnostics, and inconsistent CLI responses stop the run.
- `no_result` counts Trafilatura returns of `None` across all pages. Those returns can indicate a parsing failure and earn no credit for either count.

The controls reflect Spider's conservative rules for promoting text out of forms. A general reader may intentionally return text from these pages. Keep the two scores separate. These synthetic variations test one extraction rule and cannot estimate accuracy on unseen sites, Markdown fidelity, or speed.
