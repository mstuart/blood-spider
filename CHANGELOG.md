# Blood Spider 0.45.0

## Stop helpers when a batch times out

The [Python, Node.js and Rust clients](https://github.com/mstuart/blood-spider/blob/v0.45.0/docs/integrations.md) start each worker in its own POSIX process group. If a wrapper leaves a helper holding the output pipes, the client can stop both while the wrapper is alive. Run Spider directly or replace your wrapper with `exec` to avoid holding a pipe open.

A helper can outlive the timeout if it starts a new session or the client already collected the wrapper's exit status. On Windows the client stops only its direct child.

## Skip links padded with nonbreaking spaces

The prose reader now treats a group of links surrounded only by spacing like an ordinary link-only block. Across 1,987 development pages, both modes improved word F1 on 27 pages, lost ground on one and tied on 1,959. Plain text removed 519 extra words and Markdown removed 529. Both lost 13 matching words across two pages. Neither lost any matching two-, three- or four-word sequences on the [20 changed older stories](https://github.com/mstuart/blood-spider/blob/v0.45.0/benchmarks/daniel/LAYOUTS.md#which-pages-changed-in-045).

Check linked passages before choosing a reader. The [technical article pilot](https://github.com/mstuart/blood-spider/tree/v0.45.0/benchmarks/technical) found gaps in linked lists, headings and tables. Spider 0.45 reproduced the 13 earlier outputs exactly. Trafilatura and Readability recovered more reference text on average.

## Choose a Python reader

On [97 mixed pages](https://github.com/mstuart/blood-spider/tree/v0.45.0/benchmarks/reader_throughput), the prose worker finished first in six paired rounds against Trafilatura. Four replies were empty and one reached the Markdown depth limit. All five counted toward the measured rate of 266 attempts per second. Trafilatura returned text for all 97 at 28 attempts per second. Try `markdown_session(main=True, large_file=True)` if you need to keep a wider range of content.
