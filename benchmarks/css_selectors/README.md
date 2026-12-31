# Check native CSS results against Chromium

[The test](run.py) compares the ordered element IDs returned by Spider and by Chromium's `document.querySelectorAll`. It uses synthetic HTML in an offline page with scripting disabled. Each run prints Chromium's version, binary checksums and every mismatch. A rejected selector or missing result counts as a mismatch. The command fails if the second binary differs from Chromium.

From the repository root, supply a binary from before this change and a new one. The docs package supplies Playwright. Omit `--chromium` to use its installed browser instead.

```sh
npm ci --prefix docs
blood build --dev --frozen -o ./spider
python3 benchmarks/css_selectors/run.py /path/to/previous/spider ./spider --chromium /usr/bin/chromium
blood test --dev --engine native --frozen -k 'CSS empty' -k 'CSS class' -k 'CSS list attributes'
```

## Empty elements

Spider before this change matched Chromium 156.0.8078.79 in 17 of 75 comparisons. With the change it matched 75 of 75. The fixture contains empty elements, comments, several kinds of whitespace, character references, child elements and nonempty text. The same 25 selectors run against three arrangements so sibling, positional and nested matches can change. Controls include quoted attributes, literal colons in class names, templates and void elements.

These are development checks for a specific CSS behavior. The arrangements share examples and the totals do not estimate how often a selector will work on the web.

## Class separators in saved HTML

The class suite passes `--repair-html` to both binaries. It checks 18 selectors on two pages for a total of 36 ordered ID comparisons. The examples include literal and encoded whitespace, nonbreaking spaces, repeated attributes, and exact as well as token matches. Before this change the repaired parser matched Chromium 156.0.8078.79 on 7 of the 36 comparisons. The revised parser matched all 36. Native tests also verify that default parsing retains its previous normalization, and that the per-tag repair limit still applies.

The class change adds a source-position pass in the opt-in mode even for pages without ambiguous character references. Attribute projections still trim outer whitespace.

## Other list attributes

The `lists` suite checks 122 selectors with `--repair-html`. Fourteen combinations of element and attribute exercise the parser's list handling, including `rel` on links, `headers` on table cells and `for` on outputs. Two scalar controls cover `data-k` and `for` on labels. Each combination uses the same nine separators and seven selectors. Ten extra link selectors check presence, empty operands, the first of two `rel` attributes, token matching, negation and sibling order.

The published Linux x86-64 0.29.0 binary (SHA-256 `e91d510d48fd374f80f1fc98830f6d09fceb3d77d52b404dd1f3ae0bc2cff13f`) matched Chromium 156.0.8078.79 in 19 of 122 comparisons. All 103 differences returned valid results with the wrong IDs. For example, Chromium treats `external&nbsp;NoFollow` as a single token. Splitting at the nonbreaking space makes `[rel~=nofollow]` select the wrong link. The examples deliberately concentrate on these separators.

The local release build of 0.31.0 matched the same Chromium version in all 122 comparisons. Both versions of Spider matched Chromium on the other 75 empty-element and 36 class comparisons. The [test](run.py) prints each binary’s checksum so you can identify your own builds.
