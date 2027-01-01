# Choose a reader for your pages

Start with [the offline ferry example](../../examples/README.md#compare-readers-on-the-same-page). Compare the text, links and table cells that matter to you.

| If you need | Try | Watch for |
| --- | --- | --- |
| The body of one story | `prose --markdown` | Missing captions and secondary tables |
| Several sections on a busy page | `markdown --focus` | Lost labels and short sections |
| A broader region of the page | `markdown --main` | Menus, recommendations and repeated text |

## What did we compare?

The article run uses the 388 WebMainBench articles on 305 sites from the [resident reader protocol](../reader_throughput/README.md). The mixed run uses [5,593 pages on 4,611 sites](PROTOCOL.md). These reference regions can include replies, tables and links outside a story. Both sets have been studied during development. [The training split](FOCUS.md) excludes sites from both sets.

The article score averages over pages. The primary mixed score averages over sites, so a site with many pages still has one vote. Word F1 counts overlap with the reference and penalizes both omissions and extra words. Four-token F1 also rewards keeping nearby words together. Neither score verifies the accuracy of prices or the pairing of cells in a table.

## Verify the numbers

From the checkout root, use Python 3.12. These commands read committed counts and digests without loading private HTML.

```sh
r=benchmarks/regions
a=benchmarks/reader_throughput
python3 -IBS "$a/protocol.py" --all-known --prose --verify "$a/all62.json"
python3 -IBS "$a/footprint.py" --report "$a/all62.json" --verify "$a/retained62.json"
python3 -IBS "$r/development.py" --verify "$r/main62.json"
python3 -IBS "$r/development.py" --focus --verify "$r/focus62.json"
python3 -IBS "$r/compare_readers.py" "$a/all62.json" "$r/focus62.json"
python3 -IBS "$r/efficiency.py" --focus --reference "$r/focus62.json" --verify "$r/efficiency62.json"
```

## Run the comparison again

Use Linux, the [pinned reader environment](../reader_throughput/README.md) and the [region audit dependencies](EXPERIMENT.md). Set `py` to that Python interpreter, `articles` to the local WebMainBench 545 JSONL file and `full` to the authorized full JSONL or gzip file. Use a fresh directory. Leave the input files and raw output outside Git.

```sh
out=$(mktemp -d)
a=benchmarks/reader_throughput
r=benchmarks/regions
"$py" -B "$a/measure.py" --spider ./spider --corpus "$articles" \
  --prose --large-file --all-known --measure "$out/articles.json"
"$py" -B "$a/footprint.py" --report "$out/articles.json" --spider ./spider \
  --corpus "$articles" --measure "$out/retained.json"
"$py" -B "$r/development.py" --spider ./spider --full "$full" --run "$out/main.json"
"$py" -B "$r/development.py" --focus --spider ./spider --full "$full" --run "$out/focus.json"
"$py" -B "$r/efficiency.py" --focus --reference "$out/focus.json" \
  --spider ./spider --full "$full" --measure "$out/efficiency.json"
python3 -IBS "$r/compare_readers.py" "$out/articles.json" "$out/focus.json"
```

The region comparison reuses the pinned Trafilatura counts for the full set. The timing run reads the same 128 saved pages with both engines again and checks Trafilatura's output hashes. To replay a full Spider region report with a different executable, use `--replay REPORT` in place of `--run NEW` and keep the corresponding reader flag.
