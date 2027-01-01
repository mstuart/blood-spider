# Blood Spider 0.58.0

## Catch a currency change inside a wrapper

Keep the whole [Schema.org Offer](https://github.com/mstuart/blood-spider/blob/v0.58.0/docs/adaptive.md#check-a-price-when-the-sku-stays-the-same) in the selected row. Spider can now check a currency when the amount, currency metadata or both sit inside a wrapper. It withheld all 48 prices with changed or unverified currency in [72 synthetic cases](https://github.com/mstuart/blood-spider/tree/v0.58.0/benchmarks/offer_wrappers). The default policy still left 12 valid prices for review after a class change.

## Recover a lost renewal reply

A [queue worker](https://github.com/mstuart/blood-spider/blob/v0.58.0/docs/pipeline.md#connect-another-host) can retry an interrupted renewal once within its existing deadline. It uses the same token. A rejected or late renewal still prevents the worker from publishing that attempt’s rows.

## Check the list before the deadline

A wait with `minCount` now rejects a match if the browser returns it too late. A busy browser can take longer than the deadline to answer.

## Budget for HTML repair

For [batches of repaired table queries](https://github.com/mstuart/blood-spider/tree/v0.58.0/benchmarks/optional_markup#measure-repeated-table-queries), Spider checks for possible literal tags before scanning attributes. On a table with explicit closing tags, CSS and XPath used less CPU in both runs. With a title before the table, XPath took longer.
