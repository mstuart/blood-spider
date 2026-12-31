# Five comparisons for Spider 0.10

Use the [raw samples](results.json) to see where Spider 0.9 missed data and how each change affected earlier tasks. We ran all five drivers on the original binary and each of five cumulative builds. These are small synthetic regression tests. The labels were visible during development. They measure specific behavior and cannot predict accuracy across the web.

| Task | 0.9 | 0.10 | Comparison |
| --- | ---: | ---: | --- |
| [Ordered titles](values.py) | 1,000/1,000 | 1,000/1,000 | Scrapling 0.5.4 and lxml 6.2.1 each returned 1,000/1,000 |
| [Product destinations](links.py) | 0/4 | 4/4 | Scrapy 2.20.0 returned 4/4 |
| [Article fields](metadata.py) | 5/16 | 16/16 | Trafilatura 2.4.0 returned 14/16 |
| [Sitemap imports](sitemap.py) | 3/7 | 7/7 | Scrapy 2.20.0 returned 7/7 |
| [Rendered tables](tables.py) | 0/12 | 12/12 | markdownify 1.2.4 returned 8/12 |

## What changed

1. **Returning a list.** Both versions returned the same 1,000 titles with duplicates, quotes and accented characters. The median fell from 3.75 ms to 2.64 ms for full rows. `--values` took 2.39 ms and reduced output from 357,452 to 22,782 bytes. Scrapling took 4.41 ms and lxml took 4.54 ms in the final pass. The title test includes reading one local file and encoding JSON. Spider starts a process for each sample. The Python drivers reuse their interpreter. Each case has one warmup followed by 12 samples in rotating order.
2. **Following the right URL.** Scrapy's `LinkExtractor` selects `data-url` and Spider uses `--follow 'a.product' --follow-attr data-url`. Spider 0.9 followed two unrelated `href` links. The test compares ordered destinations after fragment removal and deduplication. Spider visits a loopback site and checks robots. Scrapy only extracts the links from memory, so the two times measure different work.
3. **Filling in missing metadata.** Each reader returned a title, author, publication date and canonical URL for comparison on four pages. Trafilatura missed two canonical URLs. Spider reads one unambiguous JSON-LD article when HTML metadata is incomplete. Its CLI also extracts the body. The [independent text comparison](../readability/) measures a different task.
4. **Finding language alternatives.** Each sitemap must produce the complete list in order. Spider 0.9 rejects the four cases that request alternate links. Spider 0.10 imported all 600 unique locations from 200 localized entries in a median of 2.25 ms. Scrapy builds requests in memory. Neither driver visits the returned URLs.
5. **Keeping table structure.** We render Markdown with cmark-gfm and compare every row and cell. The cases include literal pipes, hidden content, a subtotal and text after the table. Spider took 15.00 ms for 12 CLI calls and 2.09 ms for one `batch markdown` call. Both modes passed the same 12 cases. The in-process markdownify call took 4.80 ms for all pages.

The metadata batch took 1.66 ms for four pages, compared with 5.51 ms for separate processes and 1.43 ms for `trafilatura.extract_metadata` in memory. The batch times include JSON encoding, process startup, standard input and output, and decoding. Timing runs shared a Linux x86-64 host with other work. The numbers can vary between runs. A single result does not establish an overall speed ranking.

## Reproduce a run

Use Python 3.12. From the repository root, verify the recorded build sequence, driver hashes, scores and sample medians with the standard library.

```sh
python3 -I -B benchmarks/competition/run.py --verify
```

To collect new measurements, [build Spider](../../README.md#build-and-run) and install the comparison libraries. The test server binds only to `127.0.0.1`. The runner sends no requests to external sites.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install --only-binary=:all: -r benchmarks/competition/requirements.txt
.venv/bin/python -I -B benchmarks/competition/run.py --spider ./spider --require-complete > local.json
```

For a comparison with 0.9, replace `--spider ./spider --require-complete` with `--spider /path/to/old/spider ./spider`. The runner accepts any number of builds in order. Build the intermediate versions from commits `4c7f63f`, `1ce1788`, `d9aef41` and `29be879`. They retain the 0.9 version string until the final version bump. Use the executable SHA-256 in each result to distinguish local builds. Different toolchains and CPU settings can change that hash.

The Blood checks workflow reruns the five comparisons on the current CLI. It requires complete Spider results and saves the raw timings as the `comparison-results` artifact. Timing variation alone never fails a build.
