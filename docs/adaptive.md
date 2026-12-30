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

## How Spider checks identity

Spider checks the saved structure even when a selector still returns one result. In the example, giving the first `b` the class `price` sends the selector to the old price. The test ID still identifies the `em`, so Spider reports a `conflict` and withholds the price.

- A field can carry `id`, `itemprop`, `aria-label`, `data-testid`, `data-test-id`, `data-test`, `data-qa`, `data-cy`, `data-field`, `data-role`, `aria-labelledby`, or `name`. All saved markers must agree. Spider ignores attributes longer than 256 bytes and excludes the attribute the field reads. Spider never uses the previous value to score a match.
- A short text node immediately before the field can stop a match. For example, `Ships on` changing to `Last shipment` triggers review even if the selector and witness still agree. Spider checks up to six words in a node of at most 96 bytes. It collapses whitespace, folds ASCII case and ignores purely numeric ASCII prefixes. This check can also withhold a valid value after a translation. A matching prefix never increases confidence.
- Spider looks up to four levels above the element, stopping before the row. It saves the nearest marked container's `id` or first supported marker from `data-testid` through `name` in the list above. An unmarked wrapper can appear between the field and that container. When only the container identifies the field, the tag must also match.
- Automatic recovery requires a unique identity in both pages. If two elements share that identity, identical styling on one of them can't break the tie. A tag, parent tag, and classes can support a suggestion, but they can't authorize recovery by themselves. Without markers, losing a saved class token also triggers review on a direct hit.

The confidence score ranks structural evidence. A structural suggestion needs at least 48 points and a lead of 10 over the runner-up. The proposal and the structural match must both reach the recovery threshold. A configured witness must still resolve uniquely. A missing witness, conflicting values, failed type check, or changed row keys block recovery. See [field statuses](pages/api.md#field-status) for details.

Choose markers that keep their meaning. If a site moves every saved marker to the wrong price, Spider can still accept it. Check several representative pages before enabling recovery.

## Use existing snapshots

New recordings use version 2. Spider also reads version 1 files from the original release series. It rebuilds the additional markers in memory from the saved HTML and keeps the expected values for comparison. Older binaries can't read version 2 files. Keep a copy of your version 1 fixtures while upgrading.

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

The separate [catalog and schedule tests](../benchmarks/README.md#extraction-accuracy) measure how many valid values Spider withholds in other layouts. On 16 previously unseen event pages, Spider 0.3 withheld 12 valid times and returned four correct times.

These 24 synthetic cases exercise specific failure modes. Thirteen have a known valid price. The current matcher withholds three of those prices for review because only styling survived, the old selector points to a different price, or the witness disappeared. The first of these was a correct match in 0.2.0. The counts describe this suite only.
