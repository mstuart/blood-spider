# Blood Spider 0.20.0

## Check the value inside a matching element

Spider now withholds a previously active text field if a hidden or deleted descendant contributes text. An unchanged selector could previously return a crossed-out price with full confidence. [Check the wrapper](https://github.com/mstuart/blood-spider/blob/v0.20.0/docs/memory.md#check-the-text-inside-a-matched-element) if a saved layout starts reporting drift. This also checks corroborating text and newly populated fields in recorded rows. Explicit attributes and deliberately selected hidden elements keep their previous behavior.

## Apply XPath predicates in order

Native XPath now accepts conditions after one position per step. For example, `//li[1][not(@hidden)]` checks whether the first sibling is visible. Use `//li[not(@hidden)][1]` to select the first sibling without a `hidden` attribute. On [94 selections compared with lxml](https://github.com/mstuart/blood-spider/tree/v0.20.0/benchmarks/positions), 0.19 matched 18 and rejected 76 as unsupported. The new engine matched all 94.

## Avoid matching a rounded identifier

The [browser adapter](https://github.com/mstuart/blood-spider/blob/v0.20.0/docs/browser.md#wait-for-an-api-response) rejects unsafe integer conditions before navigation. A response with an unsafe selected integer is marked invalid. If an API returns a large ID as a string, use a string condition to keep all digits.

## Recover an abandoned claim

If a worker stops without sending a reply, pass its original claim to `spider frontier release DIR` on standard input. The queue keeps the pending visits and rejects replies from the old worker. The default delay before a new claim is one second. [Read the recovery guide](https://github.com/mstuart/blood-spider/blob/v0.20.0/docs/frontier.md#release-an-abandoned-claim) before retrying a remote job.
