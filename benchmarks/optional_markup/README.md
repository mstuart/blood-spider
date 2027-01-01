# HTML repair for saved selectors

The [saved query option](../../docs/query.md#repair-common-html-omissions-in-saved-pages) keeps the first copy of a repeated attribute and separates elements whose closing tags are commonly omitted. For example, a saved list can omit the first closing tag in `<ul><li>Oak<li>Pine</ul>`. With the default parser the first item contains both names. With `--repair-html` each item contains one name.

```sh
printf '%s\n' '<ul><li id="A" id="B">Oak<li id="C">Pine</ul>' > list.html
./spider extract list.html --css li --values --repair-html
./spider extract list.html --xpath '//li/@id' --values --repair-html
printf '%s\n' '{"steps":[{"css":"ul > li"}]}' > list.json
./spider query list.html --query list.json --repair-html
printf '%s\n' '"<ul><li>Oak<li>Pine</ul>"' | ./spider batch css li --repair-html
printf '%s\n' '"<ul><li>Oak<li>Pine</ul>"' | ./spider batch xpath '//li' --repair-html
```

The two direct extractions return `["Oak","Pine"]` and `["A","C"]`. Without the flag the default parser keeps the last copy of the attribute and returns `["Oak Pine","Pine"]` and `["B","C"]`. Recording and replay use the default parser. This option is for saved direct selectors, query plans and selector batches. It cannot be combined with URLs, renderers, schemas, baseline snapshots or memory.

## What the checks measure

[The generator](run.py) produces 64 synthetic inputs, including 26 with omitted closing tags, 24 with duplicate attributes and 14 controls with explicit end tags or correctly nested structures. Both native CSS and native XPath must return the same ordered array on each input. The table gives exact array matches out of 64 **per selector engine**.

| Parsing mode | Cheerio 1.2.0 with parse5 7.3.0 | lxml 6.2.1 with libxml2 2.14.6 |
| --- | ---: | ---: |
| Default | 14 | 14 |
| Keep first attribute only | 38 | 38 |
| Separate elements only | 40 | 38 |
| Both changes with `--repair-html` | 64 | 62 |

The two references disagree on `<dl><dt>A<dt>B<dt>C</dl>` and the equivalent sequence of three `dd` elements. Cheerio and the repaired reader treat the three elements as siblings. This version of lxml nests them, returning `["ABC","BC","C"]` for text content. The check keeps both cases in the denominator and flags any change to the reference disagreements.

These fixtures helped develop the option. They cover directly nested list items, definition terms and descriptions, paragraphs, options, rows and cells in their expected containers. The reader does not implement general browser error recovery, add implied table sections or repair arbitrary missing wrappers. It retains the 2 MiB input and 100,000 descendant limits. Reparenting stops with a limit error above a million estimated ancestor visits.

## Keep footer totals out of prices

For saved HTML with opening `thead`, `tbody` and `tfoot` tags, use [`--repair-html`](../../docs/query.md#repair-common-html-omissions-in-saved-pages) to keep each section separate. Missing closing tags can otherwise make a field like `20` read as `20 Total 30`. Spider still needs the opening tags to select sections by name.

[The section check](sections.py) generates 24 tables. It varies the closing tags for cells, rows and sections independently on plain tables, tables with two bodies and tables inside cells. Four queries per table check the values and their order. Each query has a CSS and an XPath version. We set the expected values before running the parsers.

| Parser | Exact CSS results out of 96 | Exact XPath results out of 96 |
| --- | ---: | ---: |
| Spider 0.47 and 0.48, default | 30 | 30 |
| Spider 0.47 with repair | 67 | 67 |
| Spider 0.48 with repair | 96 | 96 |
| Cheerio 1.2.0 with parse5 7.3.0 | 96 | — |
| lxml 6.2.1 with libxml2 2.14.6 | — | 96 |

In each selector language, 20 empty replies and nine incorrect replies became exact with repair. No previously correct reply changed. Both versions returned the same default results. These cases cover specific omissions in saved HTML. They do not test general browser compatibility.

### What did the repair cost?

We ran a separate 1,000-row table with ten bodies on CPU 2. Each median includes five fresh `spider batch` processes, one page per process, after a consistency check. We rotated the order and measured wall time including startup. The two runs shared a machine with other jobs. The host recorded five and four additional CPU throttling events during the respective suites.

| Table with repair | Selector | [First run](sections48.json), 0.47 → 0.48 in ms | [Repeat](repeat48.json), 0.47 → 0.48 in ms |
| --- | --- | ---: | ---: |
| Missing closing tags | CSS | 5.54 → 8.22 | 3.49 → 3.59 |
| Missing closing tags | XPath | 4.61 → 5.56 | 3.70 → 3.86 |
| Explicit closing tags | CSS | 5.38 → 7.55 | 3.66 → 3.21 |
| Explicit closing tags | XPath | 5.21 → 7.57 | 3.62 → 3.66 |

With missing tags, 0.48 took longer in both runs and returned all 1,000 values. The 0.47 query returned none. Both versions returned all values with explicit closing tags. The variation between runs makes these short measurements unsuitable for predicting throughput.

## Read a dropdown with several groups

A new `optgroup` can end a preceding option or group in the same `select`. In [the guide example](../../docs/query.md#repair-common-html-omissions-in-saved-pages), `All` belongs to the dropdown itself and the remaining choices belong to groups A and B. With `--repair-html`, selecting `select > optgroup` now reaches both groups.

The [dropdown comparison](optgroups49.json) covers six generated pages with different combinations of optional closing tags. Four selector pairs per page read group labels, grouped options, ungrouped options and all options. The expected results come from the intended tree. A correct result can be empty when a dropdown has no ungrouped options.

| Reader | Exact CSS results out of 24 | Exact XPath results out of 24 |
| --- | ---: | ---: |
| Spider 0.48 and 0.49, default | 9 | 9 |
| Spider 0.48 with repair | 11 | 11 |
| Spider 0.49 with repair | 24 | 24 |
| Cheerio 1.2.0 with parse5 7.3.0 | 24 | — |
| lxml 6.2.1 with libxml2 2.14.6 | — | 16 |

With repair enabled, each selector language gained 13 exact results and lost none. Four previously empty selections gained values. The default results stayed the same. On these pages, lxml can nest consecutive groups when the end tags are missing, so direct-child queries miss the later group. These counts apply to these saved dropdowns only.

## Separate prices after an omitted paragraph end

On `<p id=price>29<section id=was>49</section>` the old price belongs outside the paragraph. Read the current price with `--css '#price' --values --repair-html` or use the equivalent XPath. Without repair the selector can return both numbers.

[The 0.52 comparison](paragraphs52.json) covers 32 following tags that end a paragraph, six inline controls and one explicit close. Four checks per page compare the price, direct children, child order and full surrounding text.

| Reader | Exact arrays out of 156 |
| --- | ---: |
| Spider 0.51 and 0.52, default | 60 |
| Spider 0.51 with repair | 63 |
| Spider 0.52 with repair | 156 |
| Cheerio 1.2.0 with parse5 7.3.0 | 156 |
| lxml 6.1.1 with libxml2 2.14.6 | 117 |

Each Spider score applies separately to CSS and XPath. Default output stayed the same. Repair gained 93 exact matches over 0.51 without losing any. The expected arrays come from the generated layouts. These examples cover omitted paragraph ends in one container and leave other HTML parsing rules untested.

Run after installing the [comparison dependencies](#reproduce). The offline verifier needs only Python.

```sh
d=benchmarks/optional_markup
python3 -IB "$d/paragraphs.py" ../spider-0.51 ./spider > /tmp/paragraphs.json
python3 -IBS "$d/paragraphs.py" --verify /tmp/paragraphs.json
python3 -IBS "$d/paragraphs.py" --verify "$d/paragraphs52.json"
```

## Separate direct rows from a footer

With `--repair-html`, a new `tfoot` or `tbody` can close the previous row even when the file leaves out the opening `tbody`. This matters when a selector asks for the last price. A footer total of 30 after a price of 20 can make that selector return 30 or the combined text `20 Total 30`. [Try it on a local table](../../docs/query.md#keep-a-footer-total-out-of-the-last-price).

The [26 labelled probes](direct_rows55.json) use short generated tables, including fully closed and nested controls. Each score counts exact ordered values. CSS and XPath agreed within every Spider mode.

| Reader | Exact answers |
| --- | ---: |
| Spider 0.54 and 0.55, default | 8/26 |
| Spider 0.54 with repair | 10/26 |
| Spider 0.55 with repair | 26/26 |
| lxml | 26/26 |
| Cheerio | 18/26 |

All 16 changes between the repaired modes improved the answer. Eight filled a previously empty result. The other eight corrected a nonempty result. The labels preserve direct rows under `table`. Cheerio inserts an implicit `tbody`, so a direct-child selector finds a different tree on eight probes. Use `table > tbody > tr` when your input or parser supplies the wrapper.

Run these commands with the same dependencies as the other comparisons. Substitute the two trusted executable paths.

```sh
d=benchmarks/optional_markup
python3 -IBS "$d/test_direct_rows.py"
python3 -IBS "$d/direct_rows.py" --verify "$d/direct_rows55.json"
python3 -IB "$d/direct_rows.py" /path/to/spider-0.54 ./spider > direct.json
python3 -IBS "$d/direct_rows.py" --verify direct.json
```

## Ignore sample links and separate nested prices

Suppose a saved form contains `<textarea><a href="/sample">Example</a></textarea>` and a real link outside the field. A reader that treats the example as a child element follows both links. Add `--repair-html` to read only the real destination.

```sh
printf '%s\n' '<textarea><a href="/sample">Example</a></textarea><a href="/next">Next</a>' > form.html
./spider extract form.html --css 'a::attr(href)' --values --repair-html
```

The result is `["/next"]`. This option also separates two prices in `<table><tr><td><p>10<td><p>20</table>`. The next cell ends the paragraph and the preceding cell.

The [39 probes](literal57.json) check sibling order, paragraphs and values in tables, lists and definition lists. They also check links, inputs and text in six literal elements and a normal `div`. Each score counts exact ordered answers for one selector engine. The cases target known failures.

| Reader | Exact answers |
| --- | ---: |
| Spider 0.56, either setting, CSS or XPath | 12 |
| Spider 0.57, default CSS or XPath | 12 |
| Spider 0.57, repaired CSS or XPath | 39 |
| Cheerio 1.2.0 with parse5 7.3.0 | 39 |
| lxml 6.2.1 with libxml2 2.14.6 | 37 |

The two lxml differences concern order and selected values in a definition list with omitted ends. Spider gained 27 answers per engine with repair enabled, including three previously empty results. No default result changed.

### How much time did the extra scan take?

Both releases returned identical answers on the 96 earlier table probes and all 1,000 repaired values on each large table. We repeated the [five-process timing method](#what-did-the-repair-cost) on CPU 2 of a shared host.

| Repaired table | Selector | [First run](sections57.json), 0.56 → 0.57 in ms | [Repeat](repeat57.json), 0.56 → 0.57 in ms |
| --- | --- | ---: | ---: |
| Missing closing tags | CSS | 7.62 → 6.13 | 6.09 → 5.01 |
| Missing closing tags | XPath | 8.79 → 6.50 | 5.17 → 6.04 |
| Explicit closing tags | CSS | 9.79 → 8.54 | 3.96 → 5.67 |
| Explicit closing tags | XPath | 11.18 → 10.81 | 5.30 → 7.01 |

The direction changed on three of four comparisons. Startup and host load affect these medians. They cannot establish a speed advantage. To measure throughput for a long batch, keep one process open and check every frame.

```sh
d=benchmarks/optional_markup
python3 -IBS "$d/test_literal.py"
python3 -IBS "$d/literal.py" --verify "$d/literal57.json"
python3 -IBS "$d/sections.py" --verify "$d/sections57.json"
python3 -IBS "$d/sections.py" --verify "$d/repeat57.json"
python3 -IB "$d/literal.py" /path/to/spider-0.56 /path/to/spider-0.57 > literal.json
python3 -IB "$d/sections.py" /path/to/spider-0.56 /path/to/spider-0.57 > tables.json
```

## Measure repeated table queries

Spider 0.58 checks for a possible literal tag before scanning all attributes. To see how much that mattered, we ran 48 copies of a 1,000-row table through one `batch` process with `--repair-html`. All versions returned the same 1,000 prices in order for every frame. The three pages have explicit closing tags, omitted closing tags or a `title` before the explicit table. A title still requires the full scan in 0.58.

The table shows median paired changes in time from 0.57 to 0.58. Negative means faster. Parentheses count faster pairs out of six. Each [first measurement](steady58.json) and [repeat](repeat58.json) includes 0.56, 0.57 and 0.58 in all six orders after a warm-up batch per build and case. Time includes startup. CPU time counts the child process only. Wall time includes input and output on a shared machine pinned to CPU 2.

| Page | Selector | CPU | CPU repeat | Wall | Wall repeat |
| --- | --- | ---: | ---: | ---: | ---: |
| Explicit | CSS | -16.94% (5/6) | -15.53% (4/6) | +9.02% (3/6) | -13.76% (4/6) |
| Explicit | XPath | -9.87% (5/6) | -7.52% (6/6) | -8.84% (5/6) | -0.43% (3/6) |
| Omitted | CSS | -27.78% (6/6) | -10.94% (6/6) | -41.43% (5/6) | -9.82% (4/6) |
| Omitted | XPath | +4.41% (3/6) | -12.40% (5/6) | -1.54% (4/6) | -12.91% (5/6) |
| Title | CSS | -2.78% (4/6) | -1.92% (3/6) | -12.28% (4/6) | +11.95% (1/6) |
| Title | XPath | +10.99% (2/6) | +19.04% (1/6) | +19.74% (3/6) | +18.16% (1/6) |

The explicit table used less CPU than 0.57 in both runs for both selectors. The 0.56 reader still used less CPU on that table, but it missed the literal-text cases above. The title with XPath took more CPU and wall time in both runs than 0.57. The results do not support a general speedup.

```sh
d=benchmarks/optional_markup
python3 -IBS "$d/test_steady.py"
python3 -IBS "$d/steady.py" --verify "$d/steady58.json"
python3 -IBS "$d/steady.py" --verify "$d/repeat58.json"
python3 -IBS "$d/steady.py" /path/to/spider-0.56 /path/to/spider-0.57 /path/to/spider-0.58 > batch.json
```

## How does a title affect a repaired query?

Spider 0.59 stops scanning attributes after the last possible literal field. We measured the [same table workload](#measure-repeated-table-queries) with Spider 0.57, 0.58 and 0.59 in all six orders. Each batch returned all 48,000 prices in order.

These are median paired changes from 0.58 to 0.59 on the same logical CPU. Negative means faster. The counts show how many of the six pairs were faster in the [first measurement](steady59.json) and [repeat](repeat59.json). CPU time counts the child. Wall time includes reading and writing data.

| Page | Selector | CPU | CPU repeat | Wall | Wall repeat |
| --- | --- | ---: | ---: | ---: | ---: |
| Explicit | CSS | -12.09% (4/6) | +10.76% (1/6) | -7.04% (4/6) | +14.35% (1/6) |
| Explicit | XPath | -3.56% (5/6) | -0.95% (3/6) | -7.90% (3/6) | -1.25% (3/6) |
| Omitted | CSS | +6.97% (1/6) | -17.27% (5/6) | +2.14% (3/6) | -31.75% (6/6) |
| Omitted | XPath | -4.78% (4/6) | +2.04% (2/6) | +5.70% (3/6) | +0.28% (3/6) |
| Title | CSS | -10.85% (4/6) | -39.04% (5/6) | -14.35% (4/6) | -37.98% (4/6) |
| Title | XPath | -14.41% (5/6) | -11.72% (4/6) | -12.69% (4/6) | -17.05% (4/6) |

With a title before the table, both selectors used less CPU and wall time in both measurements. The size of the CSS improvement varied between runs. With explicit closing tags, CSS used more CPU in the repeat. With omitted tags, XPath took longer by wall time in both runs. Its CPU measurements disagreed.

```sh
d=benchmarks/optional_markup
python3 -IBS "$d/steady.py" --verify "$d/steady59.json"
python3 -IBS "$d/steady.py" --verify "$d/repeat59.json"
python3 -IBS "$d/steady.py" --through 0.59 /path/to/spider-0.57 /path/to/spider-0.58 /path/to/spider-0.59 > batch59.json
```

## Separate column groups

If the source omits `</colgroup>`, the second column group can appear inside the first. Use `--repair-html` before selecting direct children such as `table > colgroup::attr(id)`. Spider also closes `head` when an explicit `body` starts directly inside it at the document level.

Across [25 synthetic queries](colgroups60.json), CSS and XPath each returned 25 exact results after repair, up from nine in 0.59. The default returned six in both versions. lxml matched all 25 expectations and Cheerio matched 24. On `direct-direct` the expected path follows the source’s direct rows. Cheerio inserted a body section instead.

```sh
d=benchmarks/optional_markup
python3 -IBS "$d/test_colgroups.py"
python3 -IBS "$d/colgroups.py" --verify "$d/colgroups60.json"
```

## Reproduce

From the repository root use Python 3.12 with lxml 6.2.1, Node.js 24 and the pinned benchmark dependencies. Supply trusted executables to the CLI comparison. The first executable should use the previous default parser.

```sh
npm ci --prefix benchmarks
python3 -I -B benchmarks/optional_markup/cli.py /path/to/previous/spider ./spider
python3 -I -B scripts/repair_html.py ./spider
d=benchmarks/optional_markup
python3 -IBS "$d/test_sections.py"
python3 -IBS "$d/sections.py" --verify "$d/sections48.json"
python3 -IBS "$d/sections.py" --verify "$d/repeat48.json"
python3 -IB "$d/sections.py" /path/to/spider-0.47 /path/to/spider-0.48 > sections.json
python3 -IBS "$d/sections.py" --verify sections.json
python3 -IBS "$d/test_optgroups.py"
python3 -IBS "$d/optgroups.py" --verify "$d/optgroups49.json"
python3 -IB "$d/optgroups.py" /path/to/spider-0.48 ./spider > groups.json
python3 -IBS "$d/optgroups.py" --verify groups.json
```

[The batch comparison](cli.py) checks every default result against the previous binary, requires all repaired values to match Cheerio and verifies the exact lxml disagreements. [The CLI test](../../scripts/repair_html.py) checks direct extraction, plans with subtree removal, both batch selectors, mixed valid and invalid frames, input limits and rejected flag combinations. It also tests duplicate attributes whose raw values can decode to identical text.

To test each parser option independently, install the project toolchain and fetch the locked dependencies. The second command below checks the saved snapshot behavior. The last creates a temporary copy of the Blood sources, generates a native test using both references and checks all four parsing modes. It leaves the working tree untouched.

```sh
blood pkg fetch
blood test --engine native --frozen -k 'repair HTML' -k 'duplicate attribute'
python3 -I -B benchmarks/optional_markup/run.py
```
