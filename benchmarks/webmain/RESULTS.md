# Compare main text on 176 mixed pages

Trafilatura 2.4 had the higher observed mean F1 for article text, 0.8528 versus 0.8454 for Spider 0.23.0. The paired 95% interval for Spider minus Trafilatura runs from −0.0446 to +0.0252. Either reader could lead on another sample of sites.

The larger gap was in Markdown. The default Spider command converts the entire page. That helps when you want every visible link, but it can retain navigation and other text outside the reference. Mean F1 was 0.7267 for Spider and 0.8532 for Trafilatura. The paired interval for the difference runs from −0.1657 to −0.0870.

| Reader | Word F1 | Four-token F1 | No predicted tokens | Errors |
| --- | ---: | ---: | ---: | ---: |
| Spider article | 0.8454 | 0.8285 | 3 | 1 |
| Trafilatura text | 0.8528 | 0.8323 | 0 | 0 |
| Spider Markdown | 0.7267 | 0.7113 | 3 | 3 |
| Trafilatura Markdown | 0.8532 | 0.8324 | 0 | 0 |

Errors count in both of the last two columns. They score zero. One page was 2,400,042 bytes, above Spider's default 2 MiB input bound for both commands. We kept that page in the comparison and used the default input bound throughout.

## How the gap varies by difficulty

These breakdowns use the source's difficulty labels. They are exploratory. The overall comparison above uses every development page.

| Difficulty | Pages | Spider article | Trafilatura text | Spider Markdown | Trafilatura Markdown |
| --- | ---: | ---: | ---: | ---: | ---: |
| Simple | 46 | 0.8778 | 0.8978 | 0.8398 | 0.8975 |
| Mid | 73 | 0.8650 | 0.8694 | 0.7379 | 0.8705 |
| Hard | 57 | 0.7941 | 0.7952 | 0.6211 | 0.7954 |

The [public protocol commit](https://github.com/mstuart/blood-spider/commit/cb8dee0) fixed the sample and scoring code before we ran either reader. The first measurement completed without interruption. A second run reproduced the counts, statuses and output digests for all four readers. See the [archived results](results.json) and [replay instructions](MEASUREMENT.md).

The [split](README.md) covers 158 sites. At the time of this run, 212 pages remained reserved for [a separate comparison](PROSPECTIVE_RESULTS.md). These are mixed page types and custom text metrics. The comparison doesn't judge whether a code block runs or whether a table retained its structure.
