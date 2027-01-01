# Blood Spider 0.70.0

## Keep a list in its story

Run `spider article` on a story that introduces a list of links and continues below it. The reader can keep the link labels and skip an embedded signup form. [Try the survey example](https://github.com/mstuart/blood-spider/blob/v0.70.0/examples/README.md#check-a-list-against-the-story) to see why a list of three places supports a finding about only two.

On 775 known articles, five answers improved on word and four-token F1, two got worse and 768 matched 0.69. Both losses came from the 150-article group, where Trafilatura still led. [Check the scores and empty replies](https://github.com/mstuart/blood-spider/blob/v0.70.0/benchmarks/regions/READERS70.md).

## Read large batches

The batch reader can transfer a large input buffer directly into a validated string. The prose reader can reuse visibility checks when it renders Markdown. No flag changes are required. [Compare the cost of each change](https://github.com/mstuart/blood-spider/blob/v0.70.0/benchmarks/reader_throughput/FRAMES70.md).
