# Check native CSS results against Chromium

[The test](run.py) compares the ordered element IDs returned by Spider and by Chromium's `document.querySelectorAll`. It uses synthetic HTML in an offline page with scripting disabled. Each run prints Chromium's version, binary checksums and every mismatch. A rejected selector or missing result counts as a mismatch. The command fails if the second binary differs from Chromium.

From the repository root, supply a binary from before this change and a new one. The docs package supplies Playwright. Omit `--chromium` to use its installed browser instead.

```sh
npm ci --prefix docs
blood build --dev --frozen -o ./spider
python3 benchmarks/css_selectors/run.py /path/to/previous/spider ./spider --chromium /usr/bin/chromium
blood test --dev --engine native --frozen -k 'CSS empty' -k 'CSS class'
```

## Empty elements

Spider before this change matched Chromium 156.0.8078.79 in 17 of 75 comparisons. With the change it matched 75 of 75. The fixture contains empty elements, comments, several kinds of whitespace, character references, child elements and nonempty text. The same 25 selectors run against three arrangements so sibling, positional and nested matches can change. Controls include quoted attributes, literal colons in class names, templates and void elements.

These are development checks for a specific CSS behavior. The arrangements share examples and the totals do not estimate how often a selector will work on the web.

## Class separators in saved HTML

The class suite passes `--repair-html` to both binaries. It checks 18 selectors on two pages for a total of 36 ordered ID comparisons. The examples include literal and encoded whitespace, nonbreaking spaces, repeated attributes, and exact as well as token matches. Before this change the repaired parser matched Chromium 156.0.8078.79 on 7 of the 36 comparisons. The revised parser matched all 36. Native tests also verify that default parsing retains its previous normalization, and that the per-tag repair limit still applies.

The class change adds a source-position pass in the opt-in mode even for pages without ambiguous character references. It restores only `class` among list-valued attributes. Attribute projections still trim outer whitespace.
