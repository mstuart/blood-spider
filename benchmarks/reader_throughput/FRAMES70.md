# Check the cost of reading large batches

Use `batch markdown --prose --large-file` when your integration already has saved HTML. These comparisons measure the reader and the local client. They exclude fetching, browser rendering and process startup. [See the reader comparison](../regions/READERS70.md) for accuracy, errors and throughput against other projects.

## Which changes helped?

We tested three changes separately against 0.69 and then measured them together in 0.70. Each trial used eight new pairs of workers. The first reader switched each time. Both workers saw identical inputs in the same order. All 388 known WebMainBench pages had to match the 0.69 status and Markdown digest during warmup, measurement and the final probes.

| Change | Faster by wall time | Lower worker CPU | Lower retained PSS | Median worker CPU, before → after | Median retained PSS, before → after |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Transfer large buffers](frame-transfer.json) | 4/8 | 4/8 | 8/8 | 460 → 460 ms | 27,904 → 27,394 KiB |
| [Reuse body hints](frame-markers.json) | 6/8 | 5/8 | 2/8 | 455 → 445 ms | 27,816 → 28,382 KiB |
| [Reuse the visibility walk](frame-prune.json) | 5/8 | 7/8 | 8/8 | 465 → 435 ms | 28,132 → 27,736 KiB |
| [All changes in 0.70](frame-combined.json) | 7/8 | 7/8 | 8/8 | 505 → 415 ms | 27,914 → 27,170 KiB |

* **Buffer ownership.** Once a line spans several reads and reaches 512 KiB before the newline, Spider transfers the buffer to a validated string. A trailing carriage return counts toward this threshold. Shorter lines reuse their allocation. Worker CPU was flat overall.
* **Body hints.** The reader checks an existing normalized string and stops scanning attributes when later values cannot affect the result. This used less CPU in five pairs, tied in one and used more in two. Median retained memory rose by 566 KiB.
* **Visibility.** The Markdown reader records which subtrees it omitted. It reuses that list when selection leaves the tree intact. It can walk the page again after a structural change or when selection skipped part of the tree. The separate trial saved 30 ms of median worker CPU on the 388-page pass.

The combined build finished the timed pass in a median of 718 ms, down from 851 ms. Its wall time was lower in seven pairs and higher in one. Its CPU time was lower in seven pairs and tied in the other. Its median retained PSS fell by 744 KiB after the full pass and by 676 KiB after the last 16 small pages. Peak RSS fell in seven pairs and rose in one.

The changes share the parser and allocator. Adding their separate differences would give a misleading forecast for the combined build.

## What do these numbers cover?

The Python client and each worker share one Linux CPU. The client warms each new worker on the entire sample. The timed pass includes Python and the pipes. Worker CPU comes from Linux process ticks, which can hide small differences. Optional throttling counters cover the whole cgroup.

We sampled proportional set size (PSS) after the timed pass, then after one more copy of the largest frame and after the 16 smallest frames. The table reports the first sample. The JSON also includes resident set size (RSS) and Linux’s peak resident size (VmHWM) through the last probe. These process samples are specific to this machine and the default glibc allocator.

## Verify the saved measurements

From the repository root, run the checks with Python 3.12. You don’t need page files or a Spider binary.

```sh
a=benchmarks/reader_throughput
python3 -IBS "$a/test_frames.py"
for name in transfer markers prune combined; do
  python3 -IBS "$a/frames.py" --reference "$a/all69.json" --verify "$a/frame-$name.json"
done
```

## Repeat one comparison

Use the [licensed WebMainBench input and Python setup](README.md#repeat-or-check-a-run). Set `py` to the path of the CPython 3.12.14 interpreter in that environment. Set `BEFORE` to the recorded 0.69 build, `AFTER` to the trial or 0.70 build, and `CORPUS` to your copy of `WebMainBench_545.jsonl`. Use an unused output path.

```sh
a=benchmarks/reader_throughput
"$py" -B "$a/frames.py" --reference "$a/all69.json" --before "$BEFORE" --after "$AFTER" --corpus "$CORPUS" --measure new-pairs.json
```

To build one isolated trial, apply just one patch to a clean 0.69 checkout with `git apply`, then [build Spider](../../README.md#build-and-run). The [transfer](trial-transfer.patch), [body hint](trial-markers.patch) and [visibility](trial-prune.patch) trials retain the 0.69 version string. Each result records both executable digests. The [cross-check](check70.py) checks the recorded builds. The measurement command checks the original baseline digest and client. A different toolchain can produce a different binary.
