# Review a moved field

Use a [baseline](pages/guide.md#review-a-change) to check whether a selector still finds the right field. A page can keep the old price in a crossed-out label while moving the current price to a new element. Spider uses the element's identity to locate the field, even when its value changes.

## Try a price change

From the repository root, create a temporary fixture and record a page with a stable test ID.

```sh
dir=$(mktemp -d)
printf '%s\n' '{"rows":"article","fields":[{"name":"price","css":".price","type":"number"}]}' > "$dir/schema.json"
printf '%s\n' '<article><b class="price" data-testid="due">29</b></article>' > "$dir/before.html"
printf '%s\n' '<article><b>29</b><div><em data-testid="due">31</em></div></article>' > "$dir/after.html"
./spider record "$dir/before.html" --schema "$dir/schema.json" --output "$dir/saved.json"
./spider extract "$dir/after.html" --baseline "$dir/saved.json"
```

The extraction exits with `1`. Check `checks[0]` for a `candidate` with value `"31"`, confidence `75`, and suggested selector `[data-testid=due]`. The exported `data.price` stays `null` while the suggestion awaits review.

To accept this replacement for one run, use the same files and opt into [automatic recovery](pages/guide.md#accept-a-replacement-automatically).

```sh
./spider extract "$dir/after.html" --baseline "$dir/saved.json" --recover-at 75
```

Expect exit code `0`, status `recovered`, and `data.price` of `31`. Raising the threshold to `76` keeps the suggestion under review. The saved file stays unchanged.

## When the selector still matches

A store might move the `price` class to a tax line. Try this with the schema and temporary directory above.

```sh
printf '%s\n' '<article>Balance <b class="price" data-testid="due">29</b></article>' > "$dir/before.html"
printf '%s\n' '<article>Tax <b class="price" data-testid="tax">3</b>Balance <em data-testid="due">32</em></article>' > "$dir/after.html"
./spider record "$dir/before.html" --schema "$dir/schema.json" --output "$dir/balance.json"
./spider extract "$dir/after.html" --baseline "$dir/balance.json"
./spider extract "$dir/after.html" --baseline "$dir/balance.json" --recover-at 75
```

The first extraction reports `drift`, leaves the price empty and exits with code `1`. The second exports `32` as `recovered`. The original selector now has a different label and a different identity. Only the new element has both the saved label and the saved test ID. If you remove "Tax" from the changed page, the evidence for overriding the selector disappears. Spider withholds the price even at 75.

## How Spider checks identity

A baseline keeps structural information in each field's `fingerprint`. Spider checks it within the same row, using the row key to handle reordering. The previous field value never contributes to the score.

- A field can carry `id`, `itemprop`, `aria-label`, `data-testid`, `data-test-id`, `data-test`, `data-qa`, `data-cy`, `data-field`, `data-role`, `aria-labelledby` or `name`. Spider ignores attributes over 256 bytes and excludes the attribute being read.
- Spider looks up to four levels above the element, stopping before the row. It saves the nearest container's ID, data marker, accessible reference or name. If no ancestor in range has one, it uses the nearest accessible label or `itemprop`. When only the container identifies a field, the tag must also match.
- Spider checks short labels before the element and around wrappers. It recognizes plain text, a single text node inside a label or inline element, definition terms and table headers. Labels can have up to six words and 96 bytes. Spider collapses whitespace, folds ASCII case and ignores purely numeric ASCII labels. A change from "Ships on" to "Last shipment" can stop a direct match even if the witness agrees.
- Spider distinguishes inactive markup and secondary regions from the main field. It checks the element and its ancestors for `hidden`, `inert`, `aria-hidden="true"`, hidden inputs, deleted or struck text, `template`, `noscript`, `script`, `style` and common inline declarations such as `display: none`. It also tracks `aside`, `nav` and nested `article` regions within a row. A schema can intentionally select inactive content. Ordinary CSS queries still return all matches.

Structural suggestions need at least 48 points and a lead of 10 over the runner-up. Automatic structural recovery requires all saved identity markers to agree, with a unique match in both pages. Both the proposal and its structural score must meet your threshold. Classes alone cannot authorize recovery. See [field statuses](pages/api.md#field-status) for the possible results.

## What changes at a threshold of 75

If ordinary matching fails, `--recover-at 75` enables additional checks. Each accepted replacement below scores exactly 75. Use 76 or higher to disable these checks and keep ordinary structural recovery. Read `checks[].detail` to see which evidence Spider used.

| Change                                          | Evidence required                                                                                                                                                                                                                                                 |
| ----------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| The selector moved to another active field      | Its label and identity both changed. One replacement retains the saved marker and exact label.                                                                                                                                                                    |
| The selector moved to a wrapper                 | The unmarked wrapper directly contains the marked field and has no conflicting projected attribute. With a matching marker, a label may gain a colon or a trailing "at" or "on".                                                                                  |
| The marker disappeared                          | A unique label and tag survive in the same container. At most one marker disappeared, with no contradictory or competing marker.                                                                                                                                  |
| An inactive or secondary copy kept the selector | Spider looks for a unique match in the saved region. Without a label, this requires a marker on the field and no configured witness.                                                                                                                              |
| Two layout copies match                         | Both retain the tag and classes and return identical trimmed attributes or single-node text. Their parent elements are adjacent siblings with the same tag and distinct classes. One copy retains the unique label and the other has neither a label nor markers. |

These checks require unique saved evidence. Repeated markers or a repeated label on the same tag prevent this fallback. A configured witness must uniquely select the replacement itself. A missing witness, invalid value or changed key blocks automatic recovery. Spider never recovers a key.

Saved HTML cannot establish computed visibility. Spider checks up to 64 levels of context and inline styles up to 2,048 bytes. External stylesheets, scripts, translations and reused labels can still lead to errors. Review representative pages before enabling recovery.

## Use existing snapshots

Spider 0.4 reads versions 1 and 2. It rebuilds context and duplicate checks from the saved HTML in memory and preserves the expected values. New recordings still use version 2. Older readers can reject optional `context` and `repeated_label` metadata or new container markers, so keep your original fixtures when comparing releases.

## Reproduce the offline comparison

Run the [mutation suite](../scripts/mutations.py) from the repository root with Python 3.10 or newer. The optional second binary lets you compare results and check that the current executable can use its snapshots.

```sh
python3 scripts/mutations.py ./spider
python3 scripts/mutations.py ./spider --before ./spider-0.2.0 --verbose
```

Each binary records and replays the original page, then extracts a changed page at `--recover-at 75`. The suite checks the exported price and exit status. A correct match exports the known price. An abstention leaves it `null`. A false positive exports a wrong price or supplies one when the page has no unique valid answer.

| Reader | Snapshot | Correct | Abstained | Valid prices withheld | False positives |
| ------ | -------- | ------: | --------: | --------------------: | --------------: |
| 0.2.0  | v1       |       5 |        11 |                     7 |               8 |
| 0.3.0  | v1       |      10 |        14 |                     3 |               0 |
| 0.3.0  | v2       |      10 |        14 |                     3 |               0 |
| 0.4.0  | v2       |      10 |        14 |                     3 |               0 |

These 24 synthetic cases exercise specific failure modes. Thirteen have a known valid price. The current matcher withholds three of those prices for review because only styling survived, the old selector points to a different price, or the witness disappeared. The first of these was a correct match in 0.2.0. The counts describe this suite only.

The separate [catalog and schedule tests](../benchmarks/README.md#extraction-accuracy) informed development of the 0.4 matcher. At 75 it returned 12 of 16 valid schedule times, withheld four and returned no wrong times. Spider 0.3 returned four correct times and withheld 12. The four remaining cases lack enough evidence to distinguish a new label or time range from a different field.
