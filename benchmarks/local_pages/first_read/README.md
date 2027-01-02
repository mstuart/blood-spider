# First read of eight fictional pages

Two agents each wrote four English pages and their expected text without seeing Spider, other examples or scores. Each page represents a different fictional site. The inputs are original MIT fixtures. The [first results](first.json) use the [listing build](https://github.com/mstuart/blood-spider/commit/3540476). We ran that executable before inspecting the examples. Treat every later run as development.

For articles, the reference contains the body without the headline, byline, date, navigation or promotions. For other pages it includes the main heading, labels, values and essential actions. [Inspect the expected text](manifest.json) before applying those choices to your own task.

| Four pages per group | Spider word F1 | Trafilatura word F1 | Spider four-token F1 | Trafilatura four-token F1 | Spider wins / losses / ties |
| --- | ---: | ---: | ---: | ---: | ---: |
| Articles | 0.99405 | 0.94812 | 0.99390 | 0.92807 | 3 / 0 / 1 |
| Mixed | 0.98864 | 0.96285 | 0.97941 | 0.93042 | 2 / 1 / 1 |

The page ordering was the same on both measures. Neither worker returned an empty answer or an error. Spider kept the author and date on [the clock story](story-01.html). It missed the last term and value and the booking link on [the class page](place-class.html). Trafilatura 2.4.0 scored higher on that page. These eight synthetic examples are too small to establish a general ranking.

The [0.70 release](release.json) scored lower on the class page and matched the other seven scores. The previous development build and the first run had identical scores on all eight. Reusing workers produced the same report as separate processes. Retrying empty articles changed no scores.

## What changed after review?

The [development rerun](revised.json) changed two pages. Spider moved the clock story’s byline out of its body and recovered the class availability. It still omitted the booking link. Word and four-token F1 reached 1.00000 and 1.00000 on the four articles, and 0.99586 and 0.99571 on the four mixed pages. Neither reader returned an empty answer or an error.

To [check the missing link](../../../docs/agents.md#check-availability-and-the-booking-label), ask for the booking label directly.

## Repeat the comparison

[Set up the local comparison](../) first. From the project root, point `SPIDER` at the executable and use the Python environment from that guide.

```sh
d=benchmarks/local_pages
f=$d/first_read
"$py" -IB "$d/compare.py" "$f/manifest.json" --spider "$SPIDER" > "$work/current.json"
python3.12 -IBS "$d/diff.py" "$f/first.json" "$work/current.json"
```

The diff checks that both readers used the same HTML and expected text. Exit status 1 from the comparison means a reader failed on at least one page. Keep those rows in the scores.
