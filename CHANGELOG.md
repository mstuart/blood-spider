# Blood Spider 0.40.0

## Check what a price means

Spider can now [withhold a price](https://github.com/mstuart/blood-spider/blob/v0.40.0/docs/adaptive.md#check-a-price-when-the-sku-stays-the-same) when a page changes the recorded currency, unit or variant. The amount and product key can stay the same. Inspect the fingerprint to see which attributes Spider recorded. The check also works when a moved selector has an independent witness.

## Select one item and wait for the whole list

Use [`(//li)[1]`](https://github.com/mstuart/blood-spider/blob/v0.40.0/docs/query.md#select-one-match-across-several-parents) for the first item across several lists. Use `//li[1]` for the first item under each parent.

For a list that loads in pieces, set [`rowCountAttr`](https://github.com/mstuart/blood-spider/blob/v0.40.0/docs/browser.md#wait-for-all-rows-on-each-page) on the page marker. The browser waits for the full count before it advances. Scroll collection also checks whether a pane grew after reaching the old bottom.

## Read saved stories and Office files

The [prose readers](https://github.com/mstuart/blood-spider/blob/v0.40.0/benchmarks/daniel/LAYOUTS.md) recovered text split by line breaks inside a single article block. Word F1 rose on 20 of 1,171 older articles and tied on the rest. The older `article --text` reader still scored higher overall on that sample.

The [document readers](https://github.com/mstuart/blood-spider/blob/v0.40.0/docs/documents.md#read-text-and-metadata) preserve worksheet order across standalone chart sheets. The Word reader skips deleted cells and their note references.

## Recover from worker errors

Python, Node.js and Rust expose [single-page rejection reasons](https://github.com/mstuart/blood-spider/blob/v0.40.0/docs/integrations.md#handle-a-rejected-page). Upgrade [pipeline workers and the coordinator](https://github.com/mstuart/blood-spider/blob/v0.40.0/docs/pipeline.md#connect-another-host) together. A worker can retry a lost failure report once without restarting an accepted delay.

## Reuse secure connections

The HTTPS helper can retain up to 16 idle connections across windows. In [eight paired local runs](https://github.com/mstuart/blood-spider/blob/v0.40.0/benchmarks/mixed_rolling/POOL.md) with 16 jobs and 16 pages per window, the change cut connections from 199 to 16 and raised the median paired rate by 28.6%. [Compare window sizes and rolling output](https://github.com/mstuart/blood-spider/blob/v0.40.0/benchmarks/mixed_rolling/RESULTS.md) before choosing a schedule.
