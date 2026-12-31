# Documentation Markdown round trips

These [12 synthetic HTML fragments](cases.py) test whether another Markdown parser recovers the original code samples, headings, links, and tables. They include highlighted source, multiple examples, a nested code fence, a table cell containing a pipe, and a heading with a literal closing hash. We used them to develop the Markdown writer. They provide regression cases only. They cannot estimate accuracy on unseen sites, text extraction quality, or speed.

## Optimized builds

Spider 0.29 preserved every field on all 12 examples. Spider 0.28 lost the language labels, a heading's final hash and a link's exact destination. Read the [saved outputs and binary digests](results.json) for the two optimized Linux builds and all four comparison settings.

| Converter | Code | Language | Headings | Links | Tables |
| --- | ---: | ---: | ---: | ---: | ---: |
| Spider 0.29.0 | 12 | 12 | 12 | 12 | 12 |
| Spider 0.28.0 | 12 | 0 | 11 | 11 | 12 |
| Pandoc 3.1.11.1 | 12 | 8 | 12 | 12 | 11 |
| Markdownify 1.2.4 | 11 | 0 | 11 | 12 | 10 |
| Markdownify with language callback | 11 | 11 | 11 | 12 | 10 |
| html2text 2025.4.15 | 11 | 0 | 11 | 10 | 11 |

A separate check compared both Spider modes with markdown-it-py and cmark-gfm. Each combination checked five categories on 12 examples, for 240 checks per build. Spider 0.28 missed 56 checks. Spider 0.29 missed none. These checks overlap and use the same HTML fragments throughout.

## Prototype results

Each number counts matching pages out of 12. Both local Spider binaries identify as 0.27.0. The first is the build from `06e2db7`. The second is a single-job development build (`blood build --dev --frozen`) with fence labels and closing heading hashes preserved. The [saved outputs](prototype.json) identify the builds by SHA-256.

| Converter | Code | Language | Headings | Links | Tables |
| --- | ---: | ---: | ---: | ---: | ---: |
| Spider 0.27.0 | 12 | 0 | 11 | 11 | 12 |
| Spider prototype | 12 | 12 | 12 | 11 | 12 |
| Pandoc 3.1.11.1 | 12 | 8 | 12 | 12 | 11 |
| Markdownify 1.2.4 | 11 | 0 | 11 | 12 | 10 |
| Markdownify with language callback | 11 | 11 | 11 | 12 | 10 |
| html2text 2025.4.15 | 11 | 0 | 11 | 10 | 11 |

Both 0.27 builds encode the parentheses in `/functions/test(pattern)` as `%28` and `%29`. Encoding them on both sides of the comparison raises those link scores to 12. The other scores stay the same.

Pandoc kept all code text. Its four missed language labels were `hljs`, `lang-json`, `language-cpp`, and `language-yaml`, where the intended labels were `python`, `json`, `cpp`, and `yaml`. Markdownify's callback recovered most labels. A triple backtick in the README sample closed its outer fence early, so the parser read the following table as a second code block. The pipe in `html|md` split a cell in all three peer tools.

## What counts as a match

Each category gets one check per fragment. All entries must match in order, including the number of entries. A missing or extra code block can therefore fail both code and language checks.

- **Code checks** compare every block's exact text after removing at most one final newline from each side. Indented Markdown code blocks count.
- **Language checks** compare the first fence info word with the labels written alongside each fixture. Every page contains a labeled sample. The terminal example also has unlabeled output.
- **Heading checks** compare each heading's level and text.
- **Link checks** compare each label, parsed destination, and title. The additional `links_with_encoded_parentheses` count encodes literal parentheses in both destinations before comparing. A server can route those URLs differently, so the table keeps the exact comparison.
- **Table checks** compare all rows in each table, including cell type (`th` or `td`) and text.

The [runner](run.py) uses markdown-it-py 4.0.0 in CommonMark mode with the table extension and raw HTML disabled. It parses source and rendered HTML with Beautiful Soup's `html.parser` and collapses whitespace in heading, link label, and cell text. Preserving an HTML table as literal markup cannot satisfy this check. The checks do not compare paragraph text, styling, relative positions across categories, or syntax highlighting.

## Run the comparison

Install Pandoc 3.1.11.1 on your `PATH`. From the repository root, use Python 3.12 with the pinned packages and one or more local Spider binaries.

```sh
python3.12 -m venv /tmp/markdown-check
py=/tmp/markdown-check/bin/python
"$py" -m pip install -r benchmarks/markdown/requirements.txt
"$py" -I -B benchmarks/markdown/test.py
"$py" -I -B benchmarks/markdown/check.py ./spider
"$py" -I -B benchmarks/markdown/run.py --spider ./spider > /tmp/markdown-check/current.json
"$py" -I -B benchmarks/markdown/run.py --verify /tmp/markdown-check/current.json
```

The [live check](check.py) needs no Pandoc installation. It runs both `markdown` and `markdown --main` and compares all five fields with two parsers, markdown-it-py and cmark-gfm.

Pass multiple paths after `--spider` to compare builds in order. The JSON records tool versions, file hashes, each converter's Markdown, and every failed check. To rescore the saved [results](results.json) without running any converters, supply that path to `--verify`. Verification checks the driver and fixture hashes, parser versions, and scores against the saved outputs. It cannot authenticate which binary produced a saved output.

Spider uses the full-document `markdown` command. Pandoc reads HTML and writes GFM with `--sandbox --wrap=none`. Markdownify runs once with defaults and once with a callback that reads `language-*` or `lang-*` classes. html2text uses its defaults with wrapping disabled. Its default internal-link handling omits fragment links. These are particular configurations of tools with different target dialects. The comparison makes no claim about other options or renderers.
