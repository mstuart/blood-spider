# Blood Spider 0.32.0

## Check which form owns a field

Spider can now withhold a value when the control moves between named forms or regions. If a control points to a form by ID, Spider looks for one matching native form. A duplicate or missing owner can trigger review even when the price or postal code still matches a second selector.

[Check your recording](https://github.com/mstuart/blood-spider/blob/v0.32.0/docs/adaptive.md#check-which-form-owns-a-control) before enabling recovery. The reader rebuilds these names from older saved HTML. Keep a copy of the old recording for rollbacks.

## Keep completed visits when a pause reaches the lease deadline

A serial [frontier worker](https://github.com/mstuart/blood-spider/blob/v0.32.0/docs/frontier.md#distribute-work) can now return completed visits before the next crawl delay consumes the remaining lease. The coordinator keeps the origin on cooldown and leaves unsent URLs pending. A worker still needs enough time to fetch the robots policy and complete at least one permitted visit.

Upgrade the coordinator first. A partial reply caused by normal request spacing includes `crawl_delay_ms`. An earlier coordinator can reject that reply.

## Read older articles and archives

The [article reader](https://github.com/mstuart/blood-spider/blob/v0.32.0/docs/articles.md) checks for a story inside a misplaced heading or table cell when ordinary extraction finds no body. It requires a single candidate with substantial prose and a matching title. Use the [collection reader](https://github.com/mstuart/blood-spider/blob/v0.32.0/docs/collections.md) for an archive with several posts. It now recognizes a layout marked `not-footer` while still excluding a real footer.
