# Blood Spider 0.63.0

## Keep a corrected timetable in Markdown

The [sample timetable](https://github.com/mstuart/blood-spider/blob/v0.63.0/examples/README.md#read-a-timetable-with-a-correction) includes a caption, linked station names and a corrected boarding point. Run these commands from the folder containing the CLI and examples.

```sh
./spider prose examples/connection-table.html --markdown
./spider extract examples/connection-table.html --css 'tbody tr:first-child .current' --values
```

The first route keeps its link, hours and active entrance together. The second command prints `["North entrance"]`. A query for the entire cell would also include the old entrance.

## Keep the author's discussion

The prose reader checks for a bibliography and citations before dropping an article section named `discussion`. It can also recover linked summaries in older table layouts and recognize published steps beside voting controls.

[Compare article accuracy, speed and retained memory](https://github.com/mstuart/blood-spider/blob/v0.63.0/benchmarks/regions/PROSE.md). These results cover known development pages. Check a saved page from your site before changing a production import.
