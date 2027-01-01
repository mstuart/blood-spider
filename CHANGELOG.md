# Blood Spider 0.66.0

## Read a published newsletter

Spider can now recover long articles inside newsletter layouts and older pages that use a fieldset to frame a story. The reader checks the heading and body before accepting the text. It skips subscription controls.

## Check conflicting instructions

Run `./spider article examples/responsive.html --text`. Spider keeps one copy of matching desktop and mobile instructions. It keeps both check-in times because the wording differs.

[Check the original values before an agent imports a time](https://github.com/mstuart/blood-spider/blob/v0.66.0/docs/agents.md#resolve-conflicting-instructions).

## Compare readers

Three of 775 known articles improved by word F1. Six still returned empty bodies. Spider led Trafilatura on both F1 measures across those articles and both WebMainBench samples. Trafilatura led on the separate breakdown of 150 articles. Spider used less retained memory than Trafilatura in each timed comparison. On 388 mixed pages, the previous Spider release finished first in six of ten pairs.

On [253 additional pages](https://github.com/mstuart/blood-spider/tree/v0.66.0/benchmarks/wcxb/mixed_sites), the overall result was close. Spider led on forums and services. Trafilatura led on products and documentation. [Check an offer before importing its price](https://github.com/mstuart/blood-spider/blob/v0.66.0/docs/agents.md#check-a-product-offer).

[Reduce retained worker memory on Linux](https://github.com/mstuart/blood-spider/blob/v0.66.0/docs/query.md#reduce-worker-memory-on-linux) if you can trade some speed for a smaller footprint.

[Review every group, including losses and empty answers](https://github.com/mstuart/blood-spider/blob/v0.66.0/benchmarks/regions/READERS66.md).
