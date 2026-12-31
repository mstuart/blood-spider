# Blood Spider 0.30.0

## Catch a field moved into the wrong group

A postal code can move from shipping to billing while keeping its label, ID and matching witness. Spider now checks the nearest [named ARIA group](https://github.com/mstuart/blood-spider/blob/v0.30.0/docs/adaptive.md#check-a-named-aria-group) as well. It can reconstruct the group from saved HTML. Keep the original snapshot or memory file if you need to switch back to an earlier version.

## Resume work after an interrupted batch

A [local frontier worker](https://github.com/mstuart/blood-spider/blob/v0.30.0/docs/frontier.md) now waits when an active lease covers only some of the pending visits on an origin. If a server asks a worker to wait longer than its remaining lease, the coordinator can save completed results and the server deadline together. Unsent visits in a serial batch stay pending.

Upgrade the coordinator before remote workers. A shortened serial result carries a `deferred` count. Earlier coordinators can reject that result. The queue format stays the same.

## Remove sidebars from the main content

For [`markdown --main`](https://github.com/mstuart/blood-spider/blob/v0.30.0/docs/query.md#convert-a-page-to-markdown), Spider checks whether a block of links belongs to a narrow side column after the story or to a related-products list. Use the full conversion if you need those links. [Review the changes on known pages](https://github.com/mstuart/blood-spider/blob/v0.30.0/benchmarks/webmain/COLUMNS.md).

## Run the Linux image on ARM64

Build the [container image](https://github.com/mstuart/blood-spider/blob/v0.30.0/docs/docker.md) on x86-64 or ARM64. The release workflow tests each architecture on its own runner before publishing the shared version tag.
