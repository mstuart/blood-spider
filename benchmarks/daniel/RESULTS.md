# Spider and Trafilatura on 1,171 news pages

Spider 0.28 had higher mean word F1 across 385 sites in this DAnIEL sample. The difference was **+0.0250** over Trafilatura 2.4, with a paired 95% interval of **+0.0078 to +0.0422**. Spider returned no text on six pages. Trafilatura returned text on all 1,171. Spider 0.27 and 0.28 produced identical status, counts and output hashes on every page.

The articles date from 2011 and 2012. This result concerns the saved HTML on those sites. Trafilatura led on the [separate mixed-page comparison](../webmain/PROSPECTIVE_RESULTS.md), which used other pages, versions and weighting. Keep both in view when choosing a reader.

## How to read the scores

We gave each site equal weight in the primary comparison. We first averaged word F1 over the pages of each site. For the interval we resampled whole sites 10,000 times. The secondary page means give a publisher with 100 pages 100 times the weight of a publisher with one page. Both scores count repeated words. Four-token F1 measures overlap in consecutive sequences of four tokens. A score of 1 means all counts agree under the tokenizer. It does not establish that the wording, formatting and reading order are identical.

The totals include every selected page, including empty or failed outputs. The zero-token column includes the empty results. The higher, lower and tied counts compare pages on word F1.

| Reader | Word per site | Word per page | Four-token per site | Four-token per page | Empty | Errors | Timeouts | Zero tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Spider 0.28 | 0.8785 | 0.8917 | 0.8698 | 0.8839 | 6 | 0 | 0 | 6 |
| Spider 0.27 | 0.8785 | 0.8917 | 0.8698 | 0.8839 | 6 | 0 | 0 | 6 |
| Trafilatura 2.4 | 0.8535 | 0.8612 | 0.8419 | 0.8494 | 0 | 0 | 0 | 0 |

| Spider 0.28 minus | Site difference | Paired 95% interval | Page difference | Higher | Lower | Tied |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Trafilatura 2.4 | 0.0250 | 0.0078 to 0.0422 | 0.0305 | 580 | 432 | 159 |
| Spider 0.27 | 0.0000 | 0.0000 to 0.0000 | 0.0000 | 0 | 0 | 1171 |

## Results by language

These are page means. Some languages have many pages from a few publishers. The 260 Greek articles come from only 18 sites. The table describes the sample and cannot isolate the effect of language.

| Language | Reader | Sites | Pages | Word | Four-token | Empty | Errors | Timeouts | Zero tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Chinese | Spider 0.28 | 76 | 273 | 0.9302 | 0.9252 | 3 | 0 | 0 | 3 |
| Chinese | Spider 0.27 | 76 | 273 | 0.9302 | 0.9252 | 3 | 0 | 0 | 3 |
| Chinese | Trafilatura 2.4 | 76 | 273 | 0.8845 | 0.8774 | 0 | 0 | 0 | 0 |
| English | Spider 0.28 | 155 | 243 | 0.9120 | 0.9056 | 0 | 0 | 0 | 0 |
| English | Spider 0.27 | 155 | 243 | 0.9120 | 0.9056 | 0 | 0 | 0 | 0 |
| English | Trafilatura 2.4 | 155 | 243 | 0.9088 | 0.9005 | 0 | 0 | 0 | 0 |
| Greek | Spider 0.28 | 18 | 260 | 0.9508 | 0.9458 | 0 | 0 | 0 | 0 |
| Greek | Spider 0.27 | 18 | 260 | 0.9508 | 0.9458 | 0 | 0 | 0 | 0 |
| Greek | Trafilatura 2.4 | 18 | 260 | 0.8790 | 0.8657 | 0 | 0 | 0 | 0 |
| Polish | Spider 0.28 | 33 | 159 | 0.8510 | 0.8394 | 1 | 0 | 0 | 1 |
| Polish | Spider 0.27 | 33 | 159 | 0.8510 | 0.8394 | 1 | 0 | 0 | 1 |
| Polish | Trafilatura 2.4 | 33 | 159 | 0.8475 | 0.8340 | 0 | 0 | 0 | 0 |
| Russian | Spider 0.28 | 103 | 236 | 0.7887 | 0.7754 | 2 | 0 | 0 | 2 |
| Russian | Spider 0.27 | 103 | 236 | 0.7887 | 0.7754 | 2 | 0 | 0 | 2 |
| Russian | Trafilatura 2.4 | 103 | 236 | 0.7749 | 0.7569 | 0 | 0 | 0 | 0 |

## Which readers returned text?

The left status belongs to the named comparator. The right status belongs to Spider 0.28. A zero means that transition did not occur.

| Earlier or peer result → Spider 0.28 | Spider 0.27 | Trafilatura 2.4 |
| --- | ---: | ---: |
| empty → empty | 6 | 0 |
| ok → empty | 0 | 6 |
| ok → ok | 1165 | 1165 |

## Check the result

We [published the protocol and reader hashes](https://github.com/mstuart/blood-spider/commit/32ce957) before scoring. We used the released Linux x86-64 binaries, CPython 3.12.14 and Trafilatura 2.4.0. We published the [first completed measurement](https://github.com/mstuart/blood-spider/commit/f839fe0) before investigating individual errors. No run was interrupted. These pages are now development data.

The protocol called for disabling network access. The first run used local files and passed no URLs to readers. We did not enforce a separate network block for that run. We repeated all 3,513 calls with new sockets and connections blocked by a Linux system call filter. Every status, count and output hash matched the first measurement.

From the root of this checkout, verify the sample, counts, summary statistics and intervals with the standard library.

```sh
python3 -I -B benchmarks/daniel/experiment.py --verify benchmarks/daniel/results.json
```

To reproduce individual outputs, follow the [selection audit](README.md#reproduce-the-audit) and the [experiment instructions](EXPERIMENT.md). Use the checked-in freeze and set `report=benchmarks/daniel/results.json` for `--replay`. The [report](results.json) contains output hashes and counts. It omits article text.
