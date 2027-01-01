# Blood Spider 0.59.0

## Review a field when a different label appears

Suppose you approve two layouts, one with **Total** and one without a label. If the selector later matches **Tax**, [layout memory](https://github.com/mstuart/blood-spider/blob/v0.59.0/docs/memory.md#a-label-disappears-and-comes-back) can now flag the change even when the newest snapshot has no label.

In [29 targeted checks](https://github.com/mstuart/blood-spider/tree/v0.59.0/benchmarks/memory_labels), the default policy let through none of nine wrong fields, down from three. It also withheld 11 of 20 valid fields, one more than before. Setting `--recover-at 75` accepted 18 valid fields and three wrong ones. Review suggestions before enabling automatic recovery.

## Run repeated queries on repaired tables

With a `title` before the table, CSS and XPath queries used less CPU in [both measurements](https://github.com/mstuart/blood-spider/tree/v0.59.0/benchmarks/optional_markup#how-does-a-title-affect-a-repaired-query). Results varied on other layouts. XPath took longer by wall time on a table with omitted closing tags.

## Choose a reader for older news

In a separate [study of 276 articles](https://github.com/mstuart/blood-spider/tree/v0.59.0/benchmarks/legacy_news), Spider 0.58 averaged 0.6495 word F1 across sites and Trafilatura averaged 0.8956. Check sample output on your own pages before committing to a reader.
