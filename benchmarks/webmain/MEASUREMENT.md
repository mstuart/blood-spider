# Compare Spider and Trafilatura on the development pages

Use all [176 selected pages](README.md). Freeze the split, reader choices and scoring rules before running either reader. Keep the first completed comparison, including failed and empty predictions. Identify any interrupted attempts. Do not score the reserved sites with this runner.

## Read the same saved HTML four ways

Use the Linux x86-64 binary from the [Spider 0.23.0 release](https://github.com/mstuart/blood-spider/releases/tag/v0.23.0) and Trafilatura 2.4.0. Pass the original UTF-8 page without a URL, network access or JavaScript. Run both Spider commands in fresh processes with a 30-second timeout. Call Trafilatura in process with no timer. This experiment measures content, so don't compare execution times.

- **Primary comparison** — Spider `article FILE --text` and Trafilatura `extract(html, output_format="txt", include_comments=False)`. Both attempt to isolate main text. Spider is designed for articles. This set includes other page types.
- **Secondary comparison** — Spider `markdown FILE` and Trafilatura `extract(html, output_format="markdown", include_comments=False)`. Spider converts the document, including navigation. Trafilatura tries to isolate the main content. This comparison measures the cost of retaining other text when the user wants a clean document.

## Score the text

Render the reference Markdown and each Markdown prediction with markdown-it-py 4.0.0 in CommonMark mode with tables enabled. Parse the result in lxml without network access, drop script, style, template and noscript elements, then join text nodes with spaces. Link destinations and image attributes don't count. Use plain text predictions directly.

Apply NFKC normalization and Unicode case folding. Count consecutive word characters as tokens, except that individual Han characters in the ranges specified by the [runner](run.py) count separately. Preserve repeated words. For each page, divide twice the overlapping token count by the sum of the two token counts. Score a zero denominator as zero. Count empty or failed predictions as zero and include the page. Average over all 176 pages.

Report mean F1, F1 for consecutive four-token sequences, pages with no predicted tokens and execution errors. For each pair, resample 158 sites with replacement 10,000 times using seed 230545. Keep all pages from each sampled site. Sort the page-weighted mean word F1 differences and report values 250 and 9,750, counting from one.

This is a custom comparison of text coverage. It cannot measure table geometry, code indentation, equation fidelity or the official WebMainBench leaderboard metrics.

## Reproduce the measurement

Follow the [selection instructions](README.md) for `$work/webmain.jsonl` and the pinned Python 3.12 environment. Then install the two extra Markdown dependencies. Test the scorer without any real pages first.

```sh
"$py" -m pip install markdown-it-py==4.0.0 mdurl==0.1.2
"$py" -I -B benchmarks/webmain/test.py --markdown
"$py" -I -B benchmarks/webmain/run.py --binary ./spider --corpus "$work/webmain.jsonl" --create "$work/result.json"
python3 -I -B benchmarks/webmain/run.py --verify "$work/result.json"
```

Replace `--create` with `--replay` and supply an existing result file to compare statuses, counts and output digests for every reader. Each row stores predicted tokens, overlapping tokens, overlapping four-token sequences, status and the SHA-256 digest of the original prediction including whitespace.
