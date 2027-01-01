# Recover missing articles in two layouts

One development page changed in 0.70. All 292 previously held-out articles matched. From the repository root, run `python3 -IBS benchmarks/reader70.py dragnet` to check the [0.70 results](../regions/READERS70.md#what-changed-on-earlier-tests). The study below records the earlier changes.

Spider 0.22 returned text for all 23 pages that the previous reader left empty. Each recovery came from one of two domains that we examined during development. This is a regression check on known pages. The [original comparison](README.md) records the first run on these sites.

## Scores on the same 292 pages

| Reader | F1 | Precision | Recall | Exact pages | Empty pages |
| --- | ---: | ---: | ---: | ---: | ---: |
| Spider 0.22 | 0.9356 | 0.9256 | 0.9459 | 52 | 0 |
| Spider 0.21 | 0.8972 | 0.9255 | 0.8706 | 48 | 23 |
| Trafilatura 2.4.0 | 0.9239 | 0.8882 | 0.9626 | 29 | 0 |

We compare sequences of four tokens using the [same scoring rules](README.md) for all three readers. F1 combines page-average precision and recall. Empty results contribute zero recall and do not enter the precision average. Trafilatura still recovered a larger proportion of reference text. The new Spider result cannot establish a ranking on unfamiliar sites.

The 0.21 reader matched the [0.14 layout archive](layouts.json) on all 492 pages. The 0.22 replay checks all 492 again. It verifies the prior ten recoveries, the 23 new ones, the other 259 evaluation results and all 200 development results. The development F1 stayed at 0.9520.

## Why the old reader missed these stories

- On 13 pages, a wrapper for sharing controls also contained the headline and an explicit article body. The reader skipped both. Spider can now retry within a single article and keep the body when it finds enough prose. It ignores unrelated siblings, including sharing prompts.
- On 10 pages, the parser treated a malformed Internet Explorer conditional in the head as a declaration extending into the body. The article reader now checks the markup against the parsed declaration before retrying with a shorter terminator. It still applies the size, depth and node limits.

## Reproduce the comparison

[Prepare the two pinned Dragnet archives](README.md) in one directory and set `DRAGNET` to its path. The first command checks the published counts, scores, output hashes and changed indices offline. The second checks Spider 0.70 against the source pages.

```sh
python3 -I -B benchmarks/unseen/body.py --verify
python3 -IBS benchmarks/reader70.py dragnet --spider ./spider --data "$DRAGNET"
```

For the original 0.22 comparison, use the earlier executable.

```sh
python3 -I -B benchmarks/unseen/body.py --spider ./spider-0.22 --dragnet "$DRAGNET"
```

The [new archive](body.json) contains counts and digests for changed outputs. It does not redistribute article text. Earlier measurements remain in [the initial report](holdout.json) and [the first layout replay](layouts.json).
