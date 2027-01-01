# Blood Spider 0.50.0

## Keep row labels with their values

Use `./spider prose examples/prose-table.html --markdown` to keep the ferry routes and their vehicle counts in the same rows. [Select the column directly](https://github.com/mstuart/blood-spider/blob/v0.50.0/docs/query.md#keep-a-table-in-a-story) if you only need the counts. The batch reader uses the same rules.

Spider recognizes flat headed data tables, including small tables between article paragraphs and tables with matching accessibility roles. A table inside a preview, a navigation panel or a control can stay out of the result. Compare the full page when the source contains merged cells or a numbered code listing.

## Check coverage and cost

In [seven generated examples](https://github.com/mstuart/blood-spider/tree/v0.50.0/benchmarks/prose_tables), Spider kept the five intended tables and excluded two secondary tables. Returning the largest table took 23.40 ms per warm call, up from 7.23 ms when Spider omitted its 19,372 cells. Trafilatura 2.4.0 returned the table in 655.56 ms with its default link setting.

On [388 mixed development pages](https://github.com/mstuart/blood-spider/tree/v0.50.0/benchmarks/reader_throughput), two scores improved and 386 stayed the same. Mean word F1 rose from 0.8417 to 0.8445. Trafilatura scored 0.8623. Spider 0.50 took longer than 0.49 in six of ten paired runs.
