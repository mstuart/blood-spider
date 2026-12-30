# Check a schema against a saved crawl

Use `spider audit` to decide whether a schema is ready for a [journal export](offline.md). The command reads the committed pages offline. It returns one JSON report with field counts and page positions. URLs, HTML, field values and record keys stay out of the report.

## Try a local audit

Build the CLI and run the following commands from the repository root. In one terminal, serve the sample files on loopback.

```sh
python3 -m http.server 8765 --bind 127.0.0.1 --directory examples
```

In a second terminal, save the original product page.

```sh
dir=$(mktemp -d)
./spider crawl http://127.0.0.1:8765/original.html --depth 0 \
  --stream --journal "$dir/shop" > "$dir/pages.jsonl"
```

Stop the server. Run the audit before exporting prices.

```sh
./spider audit "$dir/shop" --schema examples/product.json --min-coverage 100 &&
  ./spider export "$dir/shop" --schema examples/product.json > "$dir/prices.jsonl"
```

Expect `pages`, `covered`, `rows` and `verified` to equal 1. A successful audit checks the rules you wrote. It cannot tell whether a valid number is the price you intended. Use a [witness](adaptive.md) if selecting the wrong number could cause harm.

## Set a threshold

A page counts as covered when it contains at least one matching row and **every** row passes. The denominator includes all committed pages, including index pages with no products. Two covered pages out of three pass `--min-coverage 66` and fail `--min-coverage 67`. The comparison uses the exact ratio.

| Exit | Meaning                                                                                                                   |
| ---- | ------------------------------------------------------------------------------------------------------------------------- |
| `0`  | At least one page is covered, the threshold is met and the audit found no failed requests, key errors or rejected fields. |
| `1`  | The audit completed but found a problem or insufficient coverage. Inspect the report.                                     |
| `2`  | Spider could not complete the audit. Check the schema, journal lock, file integrity and resource limits.                  |

The threshold defaults to 0. Lowering it allows pages with no matching row selector. It never excuses a failed field check, a failed key check or a recorded request failure. If you require a finished crawl, also check that `pending` is zero and review `skipped` before publishing an export. The report cannot recover failures that the original crawl skipped. Use [`--keep-going`](journal.md#inspect-missing-pages) to record failed requests.

## Investigate rejected rows

- `unmatched` counts pages with no matching row selector. If the schema omits `rows`, Spider treats the entire page as a row.
- `key_errors` counts pages with missing, ambiguous or duplicate keys. Spider excludes every row on such a page from `rows` and all field totals.
- `fields` lists every schema field. `ok` and `absent` for an optional field pass. Check `missing`, `ambiguous`, `conflict`, `invalid`, `drift` and `candidate` before changing selectors. `other` counts any unrecognized status.
- `review_pages` gives the first 20 zero-based positions with a key or field error. Count lines from zero in the raw `spider export DIR` output. Do not use positions in filtered exports.

## Call the Blood API

Prepare the schema once and pass it to `audit_journal`. The reader needs only `std.sys.Fs`. The returned report owns the counts and holds no journal lock.

```blood
let plan = spider.parse_prepared(schema)?
let report = spider.audit_journal(directory, plan)?
let ready = report.pending == 0 && report.skipped == 0 && report.passes(90)
```
