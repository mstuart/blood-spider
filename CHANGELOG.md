# Blood Spider 0.64.0

## Read mixed pages in Node.js and Rust

Try `await spider.markdown(html, { focus: true })` in Node.js or `spider.markdown_focus(&html)?` in Rust. Both clients support batches and persistent workers. [Run the same ferry example in Python, Node.js, or Rust](https://github.com/mstuart/blood-spider/blob/v0.64.0/docs/integrations.md#read-a-mixed-layout).

## Choose the output an agent needs

The offline `spider_read` tool accepts `prose`, `prose_markdown`, and experimental `focus_markdown`. The tool still reads only supplied HTML. [Check the result field for each mode](https://github.com/mstuart/blood-spider/blob/v0.64.0/docs/pages/guide.md#connect-an-mcp-client).

## Keep linked summaries in an archive

The prose reader can now keep an archive in its own table cell when a short note appears outside it. One of 388 previously scored WebMainBench pages improved. The other 387 outputs stayed the same.

## Compare articles and mixed layouts separately

Our earlier description of the 388 WebMainBench pages as articles was incorrect. The source contains mixed layouts and provides no article labels. On 150 known WCXB articles, Trafilatura recovered more reference text on average. Spider finished faster and retained less memory. [Compare all three samples and see where Go Readability used less memory](https://github.com/mstuart/blood-spider/blob/v0.64.0/benchmarks/regions/READERS64.md).
