# How the focus reader chooses text

Try [the ferry guide](../../examples/README.md#compare-readers-on-the-same-page) first. `markdown --focus` is an experimental choice for pages where a story, a table and unrelated links can sit in the same container. Use a selector when a specific value must survive.

## What runs on your machine?

The native executable contains [60 small decision trees](../../src/focus_model.blood). No Python runtime, model service or training data is required. The [reader](../../src/focus.blood) scores each visible text run between tags. Its 88 integer features describe the run's position, ancestors, nearby links and text density. The model uses generic markup signals such as a paragraph or footer. It receives no URL, page identifier or reference text.

Spider keeps a run if its combined score reaches −500 thousandths of a logit. Higher thresholds dropped useful short labels during development. Use the score for selection only. It does not estimate confidence. Spider can complete a paragraph, a row, a preformatted example or a short table with header cells when only some of the text survived. It can keep an adjacent section heading. Long tables, nested widgets and short links can still lose content.

When the reader finds fewer than five text runs or selects only whitespace or ASCII punctuation, it uses `--main` on the original document. It also uses that fallback when the scan would exceed 65,536 runs, 131,072 element slots including the root, or its nesting limit. Normal input and Markdown limits still apply. An image's alt text can disappear during selection. Full `markdown` retains it.

## Where did the scores come from?

The [pinned WebMainBench snapshot](https://huggingface.co/datasets/opendatalab/WebMainBench/tree/5da0972e9b58d0c7891ae75053ced97c268f52e3) supplies human-selected regions. See the [license and notices](../../THIRD-PARTY-NOTICES.md). Use a local copy you are authorized to process. Do not commit HTML, reference text, raw reader output or a feature matrix.

1. [Screen the training split](training.py). Start with the 939 records excluded from the mixed comparison solely because their sites appeared in earlier research. Reject all retained site, document and raw HTML matches from the 388 Markdown-reference and 5,593 HTML-region pages. The remaining 546 pages cover 161 sites. These sites can overlap with older external benchmarks.
2. [Remove annotation markup](screen.py) before finding text runs. [Assign approximate labels](focus_features.py) using one-, two- and three-token overlap with the reference. Repeated phrases can give a run the wrong label.
3. [Fit the classifier](focus_train.py) on 133,736 numeric rows. Group identifiers, label and token counts used for weighting are excluded from the 88 input features. The final fit includes all five training groups. [Export the trees](focus_export.py) with integer thresholds and rounded scores.

The two evaluation sets were used for development, including threshold and rule selection. Neither is a blind holdout. Check your own saved pages before adopting a reader.

## Rebuild the model

From the checkout root, set `src` to the local JSONL or gzip file. Set `py` to a Python 3.12 interpreter with the [audit dependencies](../articles/requirements.txt). Use a separate directory for the training environment.

```sh
r=benchmarks/regions
"$py" -IB "$r/training.py" --full "$src"
envdir=$(mktemp -d)
python3.12 -m venv "$envdir"
"$envdir/bin/python" -m pip install numpy==2.3.5 scipy==1.17.0 scikit-learn==1.8.0
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 "$envdir/bin/python" -IB "$r/focus_train.py" \
  --full "$src" --audit-python "$py" --check src/focus_model.blood
```

The check reconstructs the selected inputs, verifies the numeric matrix and compares the generated Blood source byte for byte. It writes temporary numeric rows outside the checkout by default. For a separate candidate, replace `--check src/focus_model.blood` with `--output /path/to/new-model.blood`. Choose a new filename.

The [comparison](READERS.md) explains how to rerun the accuracy and memory measurements.
