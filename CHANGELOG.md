# Blood Spider 0.62.0

## Read a page with more than one useful section

A ferry guide can mix directions, a boarding table and unrelated trip suggestions. Try the new experimental reader on the [saved guide](https://github.com/mstuart/blood-spider/blob/v0.62.0/examples/README.md#compare-readers-on-the-same-page).

```sh
./spider markdown examples/harbor-guide.html --focus
```

Look for `Botanical garden` and `North Pier` in the same row. The reader uses a small layout model built into Spider. You can also pass `--focus` to `batch markdown` or `focus=True` to the Python Markdown client. Choose `--main` or `--focus` for a request. Combining them is an error.

## Keep article text and check what changed

The prose reader now distinguishes story text from serialized data, filter controls and some recommendation panels. The main Markdown reader can trim repeated gallery descriptions and keep a linked card's URL out of the visible text. [Compare quality, speed, memory and losses](https://github.com/mstuart/blood-spider/blob/v0.62.0/benchmarks/regions/READERS.md) before changing an import.

## Give an agent a checked example

The [agent guide](https://github.com/mstuart/blood-spider/blob/v0.62.0/docs/agents.md) walks through a price conflict. It shows how to withhold a disputed value, inspect the exit code and check a table cell. The [agent index](https://github.com/mstuart/blood-spider/blob/v0.62.0/docs/llms.txt) links to Markdown versions of the guides.
