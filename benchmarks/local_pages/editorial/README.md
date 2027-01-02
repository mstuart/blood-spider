# Where did the readers disagree?

Spider included a ticket notice in a theatre review. Trafilatura kept it out. On a sports report, Spider kept the story in order and matched the reference exactly. Trafilatura missed part of it.

Run the same check with [the local comparison environment](../README.md#try-two-saved-pages). You can read every input and [the expected text](manifest.json) without downloading a dataset.

```sh
"$py" -IB "$d/compare.py" "$d/editorial/manifest.json" --spider ./spider
python3.12 -IBS "$d/diff.py" "$d/editorial/release.json" "$d/editorial/labels.json"
```

The first command scores your current build and Trafilatura 2.4.0. The second compares the stored reports for [Spider 0.70](release.json) and [the experimental reader](labels.json). The two Spider builds returned the same scores and statuses on all twelve pages. The `changed` array is empty. Equal scores don't guarantee identical wording.

## What counted as a match?

Two AI agents wrote these original examples and references **after** we built the experimental reader. They had no access to code, examples or reader output. We specified the page types and what the references should contain. We kept every page and the original references, including both of Spider's losses.

Each article reference includes the body and internal headings. It omits the headline, byline, date and surrounding material. Each mixed reference includes the visible main content, in order. The [scorer](../README.md#read-the-report) gives one vote to each article and one to each mixed site. Each fictional site has one page. Empty answers and errors score zero. Both readers returned text on all twelve pages with no errors.

| Pages | Spider word F1 | Trafilatura word F1 | Spider four-token F1 | Trafilatura four-token F1 |
| --- | ---: | ---: | ---: | ---: |
| Six articles | 0.98536 | 0.97390 | 0.98505 | 0.96849 |
| Six mixed pages | 0.98491 | 0.96741 | 0.96729 | 0.93348 |

These are synthetic English fixtures under the [project license](../../../LICENSE). They give us a first look at new examples. They cannot estimate performance on unseen websites. Once we inspected the answers, the pages became development examples. We keep this first result separate from subsequent fixes.

## Inspect the two original losses

```sh
./spider article "$d/editorial/a-folding-chairs.html" --text
./spider markdown "$d/editorial/m-satchel.html" --focus
./spider markdown "$d/editorial/m-satchel.html" --main
```

- On the [theatre review](a-folding-chairs.html), Spider's final paragraph gives box office details. They sit outside the review. Spider scored 0.9709 on words. Trafilatura scored 1.0000.
- On the [handlebar bag](m-satchel.html), the experimental focused reader kept the dimensions and material but dropped the labels `Width` and `Shell`. The main reader retained both. The reference also includes color choices in a form. Both readers lost text. Spider scored 0.8343 on four-token sequences and Trafilatura scored 0.9153.

## What changed after inspection?

The [revised reader](terms.json) kept the short label when its adjacent definition survived. On the handlebar bag, word F1 rose from 0.9392 to 0.9508 and four-token F1 rose from 0.8343 to 0.9153. That tied Trafilatura on both metrics. Both still omitted the form options. The other eleven scores stayed the same, including the theatre review loss.

```sh
python3.12 -IBS "$d/diff.py" "$d/editorial/labels.json" "$d/editorial/terms.json"
```

Look for one changed page with ID `m-satchel`. The six mixed pages now average 0.98684 word F1 and 0.98078 four-token F1. All twelve pages returned text with no errors. This rerun is a development measurement because the first results informed the change.

## Inspect the other ten pages

Both metrics gave the same winner on each page.

| Result | Articles | Mixed pages |
| --- | --- | --- |
| Spider led | [Towpath](a-towpath.html), [relay](a-relay.html), [sign painter](a-painted-signs.html), [plotter](a-plotter.html) | [Help desk](m-help-desk.html), [night garden](m-night-garden.html) |
| Tie | [Seed tin](a-seed-tin.html) | [Ferry](m-ferry.html), [glaze](m-glaze.html), [page index](m-page-index.html) |

The [next development build](supplements.json) dropped the separate booking notice from the theatre review and kept the four paragraphs. That page went from 0.9709 to 1.0000 on words and from 0.9703 to 1.0000 on four-token sequences. The other eleven pages kept the same scores and statuses. A broader check found that this build also dropped a visible citation. The original reports remain available above.

```sh
python3 -IBS "$d/diff.py" "$d/editorial/terms.json" "$d/editorial/supplements.json"
```
