# How much does the manifest checksum cost?

With 100 products on a local server, Spider 0.35 stored **85 extra bytes** per journal. It returned the same URLs, titles and integer prices in order. The new format [detects a damaged cursor](../../docs/journal.md#resume-a-journal-from-an-earlier-version) before skipping a pending visit.

Recording took much longer than exporting or crawling again. Use a journal when recovery or reproducible input matters. If you need fresh prices on each pass, a journal won't save a request to the store.

## Compare 0.34 and 0.35

Times are milliseconds. Each row summarizes eight matched rounds. For recording, the table gives the median of eight new journals per build. For live and export, each observation is the median of ten runs within that round. The paired ratio divides 0.35 by 0.34 in each round and then takes the median. It may favor a different build from the two individual medians.

| Set | Operation | 0.34 | 0.35 | Paired ratio | 0.35 faster |
| --- | --- | ---: | ---: | ---: | ---: |
| First | Record | 459.840 | 556.280 | 1.0967 | 3/8 |
| First | Export | 8.212 | 7.932 | 0.9244 | 6/8 |
| First | Live | 45.082 | 34.577 | 0.8863 | 5/8 |
| Repeat | Record | 274.797 | 270.910 | 1.0228 | 3/8 |
| Repeat | Export | 6.227 | 6.446 | 1.0419 | 3/8 |
| Repeat | Live | 22.168 | 21.132 | 0.9339 | 6/8 |

The [first run](manifest.json) overlapped compilation and other work. The four-CPU cgroup recorded 143 throttling events across the measured batches. We paused compilation for the [repeat](repeat.json). Other tasks continued, including an offline reader comparison. The repeat recorded zero throttling events.

Recording was slower in five of eight pairs in both sets. In the repeat, the median paired increase was about 2%. The export comparisons changed direction. The live control also moved, even though it never opened a journal. These are whole-build timings on one Linux x86-64 host. They cannot isolate the CPU cost of hashing or predict disk latency elsewhere.

## Reproduce the comparison

Build optimized versions of Spider 0.34 and 0.35 with Blood 0.0.27. Set `prior` to the path of the 0.34 executable and use `./spider` for 0.35. Run on a local filesystem using Python 3.12. Choose a new output path.

```sh
b=benchmarks/replay
python3 -I -B "$b/compare.py" --verify "$b/manifest.json"
python3 -I -B "$b/compare.py" --verify "$b/repeat.json"
python3 -I -B "$b/compare.py" --run /tmp/journal.json --before "$prior" --after ./spider
```

The [runner](compare.py) alternates which build runs first. Each build starts a fresh server and uses the [original fixture](run.py). It records the journal with a single request slot, checks each response, warms up both comparison paths and alternates live and export order. A live pass and a recording each need 101 requests including robots. Export makes none. After the timed calls the runner shuts down the site, exports again and audits every product. The first recording has no warm-up.

The journals contained 45,088 bytes in version 2 and 45,173 bytes in version 4. Those counts include the manifest and page files on this fixture. The report stores the executable and source digests, timings, request counts and output digests. Offline verification checks the saved observations for consistency. It cannot authenticate the timings.
