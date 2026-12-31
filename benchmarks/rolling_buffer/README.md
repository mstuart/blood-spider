# Compare rolling HTTP before and after a buffer change

[Compare 0.32 and a 0.33 prototype with fixed windows, rolling HTTP and the Python client](../sustained/COMPARE.md).

Read the [results from 72 crawls](RESULTS.md) or run your own comparison.

Use two optimized Linux builds from the same toolchain. Keep other host activity low.
Run from the repository root and choose a new report path.

```sh
python3 -I -B benchmarks/rolling_buffer/compare.py --before /path/to/old/spider --after /path/to/new/spider --run /tmp/rolling-buffer.json
python3 -I -B benchmarks/rolling_buffer/compare.py --verify /tmp/rolling-buffer.json
python3 -I -B benchmarks/rolling_buffer/test.py
```

Each round compares rolling HTTP on both builds and fixed windows on the new build.
All use four jobs, window 16, streaming output, zero retries and no added delay.
The [loopback fixtures](../bodies/fixture.py) serve robots rules, an index and
either 960 children of about 8 kB or 256 of about 512 kB. Each size gets 12 rounds,
with each of the six orders appearing twice. Each crawl starts a fresh process.

The [sampler](../refill_memory/measure.py) checks requests, four connections, output
order and field values. A failed crawl or unexpected JSONL byte aborts the run.
The report includes raw samples and medians. Elapsed time covers process launch
through exit. Active time starts at the first robots request. Both include monitoring
overhead. Linux reports peak RSS. Sampled peak PSS can miss short peaks between
reads. Quota events count CPU throttling across each set of 12 trials.

The last two commands run offline without either binary. Verification requires
the same benchmark sources. The server digest ignores only the release number in the unused HTTPS user agent assertion. It regenerates fixture and ordered output hashes,
checks the trial sequence and counters, and recalculates peaks and summaries.
It cannot establish compiler settings or authenticate recorded times.
The tests use simulated trials and check output hashes against archived HTTP runs.
