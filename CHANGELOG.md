# Blood Spider 0.16.0

Check many saved pages in one process, synchronize a result store while workers run and release downloaded HTML sooner.

## Read a stream of checked records

Use `spider batch extract --schema FILE` to apply a contract to newline-delimited JSON strings. For changes in label meaning, use `--baseline SNAPSHOT`. Each page returns typed rows and field statuses, or a page error. A conflicting value becomes `null`. The other fields remain available. The [CLI example](https://github.com/mstuart/blood-spider/blob/v0.16.0/docs/pages/api.md#check-multiple-fields-on-each-page) and the [Python, Node.js and Rust examples](https://github.com/mstuart/blood-spider/blob/v0.16.0/docs/integrations.md#check-typed-rows-against-a-saved-page) use the same two layout changes.

On [294 generated field checks](https://github.com/mstuart/blood-spider/tree/v0.16.0/benchmarks/checked), a saved baseline with `--recover-at 75` returned 222 correct prices and withheld 72. Schema-only extraction followed the selectors, which pointed to the wrong value or lacked a reliable label in 216 cases. Use a baseline when field identity matters. On 32 saved pages with recovery enabled, median elapsed time fell from 56.96 ms in separate CLI calls to 5.98 ms in two batches. An in-process lxml reader written for those layouts took 3.03 ms.

## Synchronize an existing crawl

Run `spider frontier changes DIR`, then save the last `seq` with your results. Resume with `--after SEQ`. A retry can retract a failed result. The index retains only the latest change per task. The [queue guide](https://github.com/mstuart/blood-spider/blob/v0.16.0/docs/frontier.md#sync-results-while-workers-continue) includes a SQLite consumer.

On a [25,001-task fixture](https://github.com/mstuart/blood-spider/tree/v0.16.0/benchmarks/changes), one late completion required 145 bytes after initial synchronization. A full export took 3,052,911 bytes. The index added 528,384 bytes to the queue file. It needs write access on first use.

## Review the tradeoffs

- Streaming crawls can release consumed pages and reuse large validated UTF-8 buffers. The 0.16 build used less peak memory in 72 paired large-response trials. Sustained HTTP crawls finished faster and HTTPS crawls took longer in both runs. [Compare the HTTP and HTTPS runs](https://github.com/mstuart/blood-spider/tree/v0.16.0/benchmarks/sustained) before choosing a request window.
- Filtering repeated previews removed 1,282 extra words and lost 27 matching words on [one previously scored article](https://github.com/mstuart/blood-spider/tree/v0.16.0/benchmarks/cards). The page still contains unrelated text.
- Use matching CLI and client versions. All three clients limit each call to 64 MiB of output. Keep text identifiers as strings if they exceed JavaScript’s safe integer range. Verify the release assets against `SHA256SUMS.txt` before installation.
