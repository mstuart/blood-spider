# Attribute decoding and selector reuse

A link such as `/tickets?day=Fri&region=US` contains a literal query separator. The bare HTML reference `&reg` cannot consume the start of `&region` in an attribute because the next character is an ASCII letter. The same restriction applies before ASCII digits and `=`. Explicit references such as `&reg;` still decode to ®.

## Compare the results

| Projection | Spider 0.23 | Spider 0.24 |
| --- | ---: | ---: |
| CSS attributes matching lxml | 2,767 of 3,195 | 3,195 of 3,195 |
| XPath attributes matching lxml | 2,767 of 3,195 | 3,195 of 3,195 |
| CSS paths selecting only the original element | 28 of 39 | 39 of 39 |
| XPath paths selecting only the original element | 39 of 39 | 39 of 39 |

See [the saved counts and mismatch positions](comparison.json).

## Run the checks

[The comparison](run.py) generates 3,195 distinct HTML attribute inputs. These include all 2,125 semicolon-terminated names from Python's HTML table, all 106 legacy names followed by ten different suffixes, and ten examples with mixed references, numeric escapes and literal characters. It compares each ordered value from `batch css 'a::attr(href)'` and `batch xpath '//a/@href'` against lxml's HTML parser. The two projections share a parser and use the same inputs.

The second check asks each executable to generate CSS and XPath paths for all 39 elements in ten saved fragments. Reusing each path on the same fragment must return just the original element's HTML. For example, a fragment can have identical tag sequences at the top level and inside a nested container. An unanchored selector can match both.

Run from the repository root with Python 3.12, lxml 6.2.1 and two trusted executables. The comparison runs offline.

```sh
python3 -I -B benchmarks/attributes/check.py ./spider
python3 -I -B benchmarks/attributes/run.py /path/to/previous/spider ./spider > /tmp/attributes.json
```

The report includes executable hashes and versions, fixture and output hashes, match counts and zero-based mismatch indices. Unexpected process failures, missing values and changed fixture counts fail the run. A candidate mismatch also produces a nonzero exit after writing the report.

These synthetic checks informed the fixes. They measure attribute decoding and positional path reuse on the listed inputs. They do not assess full HTML parsing or selector compatibility. The reader refuses a tag with more than 128 attributes requiring ambiguous reference repair to bound per-tag lookup work.
