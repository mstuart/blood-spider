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

For a longer example, [compare twelve pages](editorial/). Check where Spider lost the label for a measurement and where Trafilatura kept a booking notice out of a review.

For a second set of examples, [inspect six articles and six mixed pages](field_notes/). The first comparison shows where the focused reader dropped service names and exit codes.

[Read eight pages before and after review](first_read/). The initial evaluation caught a byline in a story and a missing availability count in a class listing. To check just two HTML variations, use [the four layout controls](layouts/manifest.json).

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

## Check what a retry changes

The [saved bus notice](stops.html) has an empty loading area and four paragraphs in a separate fragment. The [reference](retry.json) includes the temporary stop and omits a hidden draft headline. Run both readers on the same file twice. Change only Spider's recovery setting.

```sh
"$py" -IB "$d/compare.py" "$d/retry.json" --spider ./spider > "$work/before.json"
"$py" -IB "$d/compare.py" "$d/retry.json" --spider ./spider --resolve-streams > "$work/after.json"
python3.12 -IBS "$d/diff.py" "$work/before.json" "$work/after.json"
```

Look at `changed[0]`. For `stops`, Spider goes from `empty` to `ok`. Both F1 scores rise from 0 to 1. The notice says the council will **review** the route on Thursday. It gives no date for the return to the terminal.

Use the same steps to compare two builds. Change `--spider` in the second command and keep the reader settings fixed. The comparison runs offline with the Python standard library.

- `summary.article.delta` and `summary.mixed.delta` give the later value minus the earlier value. Positive score changes mean higher accuracy. Positive changes in `empty` or `errors` mean more failures.
- `paired` counts pages that improved, regressed, or tied on each measure. `changed` lists IDs where a score or status changed. Equal scores can hide different wording.
- The command matches pages by ID, so file order can differ. It checks site labels, page kinds, HTML and reference hashes, package and Python versions, and Trafilatura's scores and statuses. If a control changes or a summary disagrees with its rows, it exits with `2` and prints no report.
- Exit `1` keeps the comparison and flags a reader error in either run. Exit `0` allows empty results.

## Check how much the sites affect the result

A few large gains can raise the average even when another reader wins on more pages. To see both, run this offline check on the JSON report. It uses Python 3.12 and the standard library.

```sh
python3.12 -IBS "$d/intervals.py" "$work/report.json"
```

With one report, `difference` is Spider's F1 minus Trafilatura's. With two reports, the command checks the [same inputs and control](#check-what-a-retry-changes) and subtracts the first Spider result from the second. Try the [saved examples](field_notes/) from the repository root.

```sh
d=benchmarks/local_pages
f=$d/field_notes
python3.12 -IBS "$d/intervals.py" "$f/first.json"
python3.12 -IBS "$d/intervals.py" "$f/first.json" "$f/revised.json"
```

Read `summary.mixed.paired.four`. Spider trailed Trafilatura by 0.02749 on the first run. The revision gained 0.02749 over the first build, improving three pages and tying on three. Each group has only six sites, so `interval_95` is `null`. Check `unavailable` for the reason.

For groups with at least ten sites, the command draws 10,000 samples of whole sites with replacement. Each draw keeps both readers' answers together, including errors and empty answers. Articles keep one vote per page. Mixed pages keep one vote per site. If the 95% interval includes zero, a different mix of sites could reverse the lead. Resampling pages you used during development cannot tell you how the readers will perform on new sites.

For reproducibility, the command sorts sites by label and uses the same random seeds and percentiles as the WCXB [article](../wcxb/guides65/stream_intervals.py) and [mixed](../wcxb/mixed_sites/compare.py) comparisons. It takes the 250th and 9,750th sorted differences. Changing a site label can change which sites appear together in a draw.

The command accepts regular reports up to 16 MiB each and up to 10,000 sites per group. Exit code `1` keeps the results and flags a reader error. Exit code `2` means the comparison failed.

## Reuse Spider across files

For a folder of short pages, add `--persistent` to either comparison command. Spider opens workers as it needs them for ordinary articles, large articles, and mixed pages. Each page keeps its own status. The command checks the executable hash before the first page and after the last. Keep the binary fixed throughout the run. If the hashes differ, it discards the report. After a connection failure the next page starts a new worker for that mode. If a worker's final exit disagrees with its answers, the command exits with `2` and withholds the report.

On 64 short pages, worker reuse cut median command time from **1,056 ms to 770 ms**. It used more memory. Median sampled peak proportional set size (PSS) rose from **31.9 to 36.8 MiB** for Python and its Spider processes together. Choose the default if memory is tight.

The [measurements](timing.json) use the [guide reader](https://github.com/mstuart/blood-spider/commit/43e3ac21333e072e8ab606a307c67b353cd4a98e) with Python 3.12 on one Linux x86-64 CPU. The script generates 32 variants of each example. It alternates command order for eight timed pairs after one warmup pair, then samples memory about every 10 ms for four separate pairs. Short peaks can fall between samples. All 26 JSON reports matched byte for byte. The persistent run finished first in seven of eight pairs. Other work ran on this host. The examples measure startup and processing costs on small files. They don't establish a speedup on larger pages.

We [repeated the measurement](timing-labels.json) with the new reader and the final hash check. Median elapsed time fell from **1,417 ms to 972 ms**. Median sampled peak PSS rose from **28.8 to 32.8 MiB**. Worker reuse won seven of eight timed pairs. The 26 reports agreed within this run. Compare modes within each run because host load varied.

To repeat the measurement on Linux, replace `0` with a CPU available to your process.

```sh
taskset -c 0 "$py" -IB "$d/timing.py" ./spider
```

## Read the report

- **Check the exit code.** Code `0` means both readers finished. They can still return empty answers. Code `1` means the report includes at least one reader error. Code `2` means setup or input failed. Discard any output from that run.
- **Start with `rows`.** Each reader has a status and two F1 scores. A score of 1 means every expected unit matched with no extras. `word` counts repeated words. `four` compares consecutive groups of four tokens and catches changes in order. Empty and failed answers score zero.
- **Compare like pages.** Each article gets one vote. For mixed pages, the command averages each site's scores first, then gives each site one vote. Under `paired`, wins, losses, and ties count individual pages from Spider's perspective.
- **Check what you share.** The JSON includes labels, content hashes, scores, package versions, and the executable hash. It omits paths, page text, and references. Labels and hashes can still identify a source.

The [article scorer](../wcxb/run.py) compares lowercase words and case-sensitive sequences. It treats an article shorter than four words as one sequence. For mixed pages both readers produce Markdown. The [mixed scorer](../webmain/run.py) converts it to text, normalizes Unicode, folds case, and counts individual Han characters. Trafilatura excludes comments in both modes. Spider uses `article` and `markdown --focus`.

Use the report for accuracy. By default Spider starts one process per page. Both modes give each Spider request 30 seconds. Trafilatura runs inside Python without a separate timeout. For matched worker speed and memory, [run the timed comparison](../reader_examples/SUPPLEMENTS.md#how-fast-were-the-readers).

## Check the scorer

Run the tests from the repository root in the same shell.

```sh
python3.12 -IBS "$d/test_score.py"
python3.12 -IBS "$d/test_peers.py"
python3.12 -IBS "$d/test_diff.py"
python3.12 -IBS "$d/test_intervals.py"
"$py" -IB "$d/test_compare.py" ./spider
```

We checked the command against two groups in the [reader study](../reader_examples/GUIDES.md#where-did-each-reader-win). With the same guide reader, both extractors reproduced the word and four-token scores on every one of the 150 replay articles. They also reproduced all four site averages and the error and empty counts for 253 mixed pages, including two larger than 2 MiB. Trafilatura led on the articles. Spider led on the mixed site averages. These checks reuse previously scored pages.
