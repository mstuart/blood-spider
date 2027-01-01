# Compare Spider and Trafilatura on your pages

Use this local check when you know what each page should say. Give both readers the same saved HTML and compare each answer with your reference. You get one JSON report with separate results for articles and mixed pages, including errors and empty answers.

## Try two saved pages

Start in a source checkout with Python 3.12 and a matching Spider executable at `./spider`. These commands use a temporary virtual environment on Linux or macOS. Only the dependency install needs a network connection.

```sh
work=$(mktemp -d)
python3.12 -m venv "$work/venv"
py="$work/venv/bin/python"
d=benchmarks/local_pages
"$py" -Im pip install --only-binary=:all: -r "$d/requirements.txt"
"$py" -IB "$d/compare.py" "$d/sample.json" --spider ./spider
```

Check `summary.mixed` first. Both readers keep the fares and the rule about children on the [ticket page](tickets.html). Each scores 1.0 on both measures. On the [depot announcement](depot.html), the reference includes the two paragraphs and leaves out the headline. Spider scores 1.0 on word F1 and Trafilatura scores 0.966. These two examples test the command. They don't estimate performance on other sites.

## Prepare your own comparison

1. Save HTML files you have permission to evaluate in a folder outside the checkout. Use UTF-8 and keep the JSON string for each page within 4 MiB, counting quotes and escapes.
2. Create `pages.json` beside the files. Copy the structure of [sample.json](sample.json). Choose the expected text before you inspect either reader's output. For an article, decide whether to include its headline and byline. For a mixed page, include the headings, labels, and values you need in reading order.
3. Use one entry per page. Give each page a distinct `id` and use the same `site` label for all pages from one site. Both labels accept 1 to 96 letters or digits from ASCII, periods, underscores, and hyphens. Use anonymous labels if you plan to share the report.

For example, save a file named `office.html` and replace this reference with the words you expect from it.

```json
[
  {
    "id": "hours",
    "site": "station",
    "kind": "mixed",
    "html": "office.html",
    "reference": "Ticket office hours Monday to Friday 7 am to 6 pm"
  }
]
```

Set `kind` to `article` or `mixed`. The reference must contain at least one word for an article or four tokens for a mixed page. Give a relative path inside the manifest folder. The command rejects symlinks and duplicate HTML. It enables `--large-file` for mixed pages and articles over 2 MiB.

Run the next command in the same shell. Replace the manifest path with yours. Save each run under a different name.

```sh
"$py" -IB "$d/compare.py" "$HOME/saved/pages.json" --spider ./spider > "$work/report.json"
```

To check recovery on empty articles, run it again with `--resolve-streams` and a new output path. Compare the input and reference hashes before interpreting score changes. Keep the first result, including failed pages. Once you use a page to change the reader, count future runs on it as regression tests. Set aside separate sites to evaluate new behavior.

## Read the report

- **Check the exit code.** Code `0` means both readers finished. They can still return empty answers. Code `1` means the report includes at least one reader error. Code `2` means setup or input failed. Discard any output from that run.
- **Start with `rows`.** Each reader has a status and two F1 scores. A score of 1 means every expected unit matched with no extras. `word` counts repeated words. `four` compares consecutive groups of four tokens and catches changes in order. Empty and failed answers score zero.
- **Compare like pages.** Each article gets one vote. For mixed pages, the command averages each site's scores first, then gives each site one vote. Under `paired`, wins, losses, and ties count individual pages from Spider's perspective.
- **Check what you share.** The JSON includes labels, content hashes, scores, package versions, and the executable hash. It omits paths, page text, and references. Labels and hashes can still identify a source.

The [article scorer](../wcxb/run.py) compares lowercase words and case-sensitive sequences. It treats an article shorter than four words as one sequence. For mixed pages both readers produce Markdown. The [mixed scorer](../webmain/run.py) converts it to text, normalizes Unicode, folds case, and counts individual Han characters. Trafilatura excludes comments in both modes. Spider uses `article` and `markdown --focus`.

Use the report for accuracy. Spider runs once per page with a 30-second timeout. Trafilatura runs inside Python without a separate timeout. For matched worker speed and memory, [run the timed comparison](../reader_examples/GUIDES.md#what-did-extraction-cost).

## Check the scorer

Run the tests from the repository root in the same shell.

```sh
python3.12 -IBS "$d/test_score.py"
python3.12 -IBS "$d/test_peers.py"
"$py" -IB "$d/test_compare.py" ./spider
```

We checked the command against two groups in the [reader study](../reader_examples/GUIDES.md#where-did-each-reader-win). With the same guide reader, both extractors reproduced the word and four-token scores on every one of the 150 replay articles. They also reproduced all four site averages and the error and empty counts for 253 mixed pages, including two larger than 2 MiB. Trafilatura led on the articles. Spider led on the mixed site averages. These checks reuse previously scored pages.
