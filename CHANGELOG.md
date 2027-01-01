# Blood Spider 0.69.0

## Recover an article from saved fragments

If `article` finds a title and no body, try `--resolve-streams`. Spider can join fragments already in the file without running JavaScript. It leaves successful first reads alone. [Check the evidence with Python](https://github.com/mstuart/blood-spider/blob/v0.69.0/docs/agents.md#check-a-saved-article-before-answering) or call `spider.stream_article(html)?` in Blood.

The retry recovered one of five missing bodies on 775 known articles. It took 3.9% longer than the default reader in the median paired comparison. Trafilatura still led on the 150-article group.

## Get less repeated text

The article reader can keep one copy of matching screen layouts and skip lists of related posts when separate prose survives. The experimental `markdown --focus` reader can retain closing paragraphs and omit long lists of form choices.

[Compare accuracy, speed, and retained memory](https://github.com/mstuart/blood-spider/blob/v0.69.0/benchmarks/regions/READERS69.md) on the same saved pages. The report includes page losses, errors, and empty responses.
