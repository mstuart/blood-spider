# Blood Spider 0.21.0

## Reuse a worker for repeated extraction

The [Python, Node.js and Rust clients](https://github.com/mstuart/blood-spider/blob/v0.21.0/docs/integrations.md#reuse-a-worker-across-batches) can now keep one worker open across requests. Each worker loads a fixed schema, baseline or set of approved layouts. The existing one-shot methods still work.

Send one request at a time. A missing row or a conflict in the data leaves the worker available. A timeout, a broken reply or an unexpected exit ends the session. Close the session to release the worker and check the final exit status against every reply.

[Compare fresh workers, sessions and a custom lxml reader](https://github.com/mstuart/blood-spider/tree/v0.21.0/benchmarks/sessions) on the same 294 price decisions. The release checks now run the integration guide against the actual wheel, npm package and Rust crate.

## Read a changing list in Chromium

The [changing-list check](https://github.com/mstuart/blood-spider/tree/v0.21.0/benchmarks/ticker) reads 100 cells that update together. A browser extraction now reads its matches in one browser task. Previously a row could change while Spider was reading the next one. When a list changes while the load button is disabled, [collection](https://github.com/mstuart/blood-spider/blob/v0.21.0/docs/browser.md) keeps the distinct values it has already observed on a stable list.
