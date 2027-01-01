# Catch a currency change when the number stays the same

A shop can keep the same product and price selector but switch currencies. An amount of 29 in yen and the same number in US dollars need different treatment. [Use an Offer within the row](../../docs/adaptive.md#check-a-price-when-the-sku-stays-the-same) to record a currency alongside the price.

## What changed?

Spider 0.58 checked the currency when a wrapper surrounded the price, the metadata or both. The [72 synthetic pages](run.py) cover those three layouts and one with no wrappers. Each layout has two selector variants and nine changes.

- In 24 controls the price stays at 29, moves to 31 or uses ` usd ` for the currency.
- In 48 cases the currency changes to JPY, becomes invalid, empty or missing, gains a conflicting second code or sits on hidden metadata. Withhold the price on all 48.

The counts below apply separately to single baselines and approved memory. Both gave the same results. A candidate has a null price and needs review. An unverified return means a reader exported a number when the currency needed review. All readers kept stock at 8 on every page.

| Policy | Valid returns / 24 | Valid candidates | Unverified returns / 48 | Other candidates | Drift or rejection |
| --- | ---: | ---: | ---: | ---: | ---: |
| Spider 0.57, default | 12 | 12 | 18 | 18 | 12 |
| Spider 0.58, default | 12 | 12 | 0 | 0 | 48 |
| Spider 0.57, recovery at 75 | 24 | 0 | 36 | 0 | 12 |
| Spider 0.58, recovery at 75 | 24 | 0 | 0 | 0 | 48 |
| lxml 6.2.1, numeric XPath | 24 | 0 | 48 | 0 | 0 |
| lxml 6.2.1, explicit USD check | 24 | 0 | 0 | 0 | 48 |

Replaying 0.57 recordings with 0.58 gave the same counts as fresh 0.58 recordings. [The report](results.json) includes the status, price and stock for each case. Renaming the price class still sends 12 valid controls to review by default. Set a recovery threshold only after testing the errors it permits on your pages.

Both lxml examples use `itemprop="price"`, which survives the class change. The second example adds a rule requiring a single visible USD code. For a known template, an explicit rule can be sufficient. This test covers simple wrappers on one product. It does not measure arbitrary Microdata, multiple currencies, conversion rates or errors in the original recording.

## Reproduce

From the repository root, check the report with the Python standard library. For a new measurement supply both executables and lxml 6.2.1. Keep the old executable first.

```sh
d=benchmarks/offer_wrappers
python3 -IBS "$d/test.py"
python3 -IBS "$d/run.py" --verify
python3 -IB "$d/run.py" /path/to/spider-0.57 /path/to/spider-0.58 > offers.json
python3 -IB scripts/offer_currency.py /path/to/spider-0.58 --writer /path/to/spider-0.57
```
