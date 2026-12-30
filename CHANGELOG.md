# Blood Spider 0.4.0

Spider can now distinguish a moved field from a stale selector in more layouts. You can inspect each decision in an offline HTML report, read a dynamic page after an interaction and keep native workers alive across crawl jobs.

## Check a redesign

Run this example from a [source checkout](https://github.com/mstuart/blood-spider/tree/v0.4.0). The command exits with code 1 because the price needs review. Open `review.html` and choose **Witness** to compare the current price with the crossed-out one.

```sh
./spider inspect examples/changed.html --baseline examples/regression.json --output review.html
```

The [inspector](https://github.com/mstuart/blood-spider/blob/v0.4.0/docs/inspect.md) displays the native checks alongside an interactive tree, CSS and XPath previews, and downloadable matches. Reports contain the source page. Keep them private.

Automatic recovery stays off by default. At `--recover-at 75`, Spider can match short labels across wrappers, ignore inactive copies and recover a field after its old selector moves to a different value. The replacement needs independent evidence. A configured witness must uniquely identify it. See [the matching rules](https://github.com/mstuart/blood-spider/blob/v0.4.0/docs/adaptive.md).

## Automate and schedule

- [Browser plans and sessions](https://github.com/mstuart/blood-spider/blob/v0.4.0/docs/browser.md) support form controls, key presses, hover, navigation, reload and waits for text, attributes and element states. Extract values from the open page. Live requests stay on the approved origin and use GET.
- [Pipeline workers](https://github.com/mstuart/blood-spider/blob/v0.4.0/docs/pipeline.md) support `--persistent`, `--idle-timeout` and transactional `enqueue`. The default still starts a process for each seed. Upgrade the scheduler and worker binary together before enabling persistence.

## Measurements

| Fixture | Correct in 0.3 | Correct in 0.4 | Wrong in 0.4 |
| --- | ---: | ---: | ---: |
| Catalog | 87/96 | 96/96 | 0 |
| Talk start times | 4/16 | 12/16 | 0 |
| Rail platforms without a witness | 4/12 | 9/12 | 0 |
| Rail platforms with a witness | 4/12 | 5/12 | 0 |
| Prices | 10/13 | 10/13 | 0 |

We held back the rail pages until the matching rules were frozen. Both rail schemas rejected all six invalid cases. The remaining valid values need review. These figures describe specific local fixtures with recovery at 75.

Persistent workers processed 99.04 seeds/s with one slot and 148.01 with four. One-shot workers processed 70.45 and 135.91 respectively. The four-slot advantage varied across trials. The sampler missed many short-lived processes, which limits comparisons of peak memory. Read the [methods, raw samples and comparisons](https://github.com/mstuart/blood-spider/tree/v0.4.0/benchmarks) before sizing a crawl.

## Upgrade

Verify your archive against `SHA256SUMS.txt`. The [Homebrew formula](https://github.com/mstuart/blood-spider/blob/v0.4.0/docs/homebrew.md) and [Docker guide](https://github.com/mstuart/blood-spider/blob/v0.4.0/docs/docker.md) cover other installations. The optional Chromium and Python adapters live in the source tree.

Spider reads version 1 and 2 snapshots and rebuilds the evidence from saved HTML. New recordings include additional version 2 metadata that older readers can reject. Keep the original snapshots if you need to roll back. Check existing fixtures for newly detected label changes before enabling recovery.
