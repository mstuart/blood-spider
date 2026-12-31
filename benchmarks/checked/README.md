# Compare checked extraction on saved HTML

Can a batch replace one Spider process per page without changing which prices reach the caller? The [runner](run.py) compares the same executable in three modes. Each pair must return identical values and field statuses across 32 pages. A custom lxml reader shows the cost of resolving these specific labels in a running Python process.

## Time to read 32 pages

Spider 0.16.0 returned the same values and statuses in both command formats for all three modes. Batch extraction finished sooner in all seven paired rounds for each mode.

| Mode | One process per page, median | Batch, median |
| --- | ---: | ---: |
| Schema only | 56.39 ms | 5.00 ms |
| Strict baseline | 56.62 ms | 5.33 ms |
| Baseline with recovery at 75 | 56.96 ms | 5.98 ms |

The custom lxml reader took **3.03 ms** at the median. It ran in-process and knew the expected names and page structure in advance.

These are local observations from a shared Linux x86-64 host with an AMD EPYC 9V74 and a four-CPU quota. The run used a release build, CPython 3.12.14, lxml 6.1.1 and libxml2 2.14.6. The first single-page schema round took 469.41 ms. The other six took 50.21 to 57.83 ms. All samples remain in the results.

## Which prices belong to the requested labels?

The [association fixtures](../associations/fixtures.py) generate three routes, grouped fare and tax columns, and prices with multi-part accessible names. Some pages change prices or reorder columns. Others reuse IDs for different names, remove a reference, or make a match ambiguous.

The source records determine 294 answers before the HTML is read. Of those, 222 have valid prices and 72 require a null. A wrong publication includes both a price for a different label and a price without a valid association. The table scores each reader against this same answer key.

| Reader | Correct | Wrong | Withheld | Valid prices withheld |
| --- | ---: | ---: | ---: | ---: |
| Schema only | 78 | 216 | 0 | 0 |
| Strict baseline | 75 | 0 | 219 | 147 |
| Baseline with recovery at 75 | 222 | 0 | 72 | 0 |
| Custom lxml reader | 222 | 0 | 72 | 0 |

**Schema-only extraction followed all 294 selectors.** A separate positional check confirms this. The schema asks for a particular position or element, with no saved label history. That position supplied 144 prices under the wrong label and another 72 without a valid association. Use a recorded baseline when a change of label should block publication. On these pages, recovery at 75 also retrieved the 147 usable prices that strict checks withheld.

## What the timer covers

The [archive](results.json) records each method's elapsed nanoseconds and a SHA-256 digest of its outputs. Each round covers 22 tables and 10 accessible-name pages. After one warmup, seven rounds rotate the starting reader so each method occupies every position once. Each batch runs before its corresponding single-page command in three of the seven rounds.

- **One process per page** starts 32 `spider extract` commands. Each reads an existing local HTML file and the schema or baseline. Python decodes the full JSON diagnostics.
- **Batch** starts two `spider batch extract` commands, one per schema or baseline. Python encodes the in-memory HTML strings as JSON Lines, writes them to stdin and decodes the compact replies.
- **Custom lxml** uses precompiled XPath expressions and parses HTML strings in Python. It indexes IDs, resolves explicit references and accepts only a unique match for the expected names. It knows the markup and labels in advance and returns the prices directly. It has no child process, JSON exchange, schema validation, saved baseline or review diagnostics.

Preparation, recording the baselines, and scoring happen outside the timer. The measurements include process startup, input and output differences. They describe these small local pages. They don't isolate parser speed or estimate network crawl throughput.

## Run the checks

From the repository root, verify the archived outputs, sample order, checksums, counts and medians with Python 3.11 or later. These commands need only the standard library.

```sh
python3 -I -B benchmarks/checked/run.py --verify
python3 -I -B benchmarks/checked/test.py
```

To compare a local [Spider build](../../docs/pages/start.md#build-the-cli) with the archive, run the three batch modes without timing. The check records fresh baselines and compares values and statuses. It ignores the executable's version and digest.

```sh
python3 -I -B benchmarks/checked/run.py --check ./spider
```

For the full comparison, use a release build and Python with `lxml==6.1.1` installed. The smoke test runs each reader once without timing. The second command collects all seven rounds. The runner uses generated HTML and makes no network requests.

```sh
python3 -I -B benchmarks/checked/run.py --smoke ./spider
python3 -I -B benchmarks/checked/run.py --spider ./spider > checked-local.json
python3 -I -B benchmarks/checked/run.py --verify checked-local.json
```

The archive stores the shared outputs once per mode. Arrays follow fixture order within each family, with all tables first. Within each page, routes appear in harbor, central and airport order. Table fields follow adult fare, adult tax, child fare and child tax. Each timing entry lists the method, nanoseconds and output digest.
