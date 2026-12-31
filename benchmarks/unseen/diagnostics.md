# Investigate article abstentions

Spider 0.13.0 returned no text for 33 of the 292 [held-out articles](README.md). Each reference had at least 156 word tokens. A lack of reference text cannot explain these misses. We inspected them after freezing the reader. Future changes based on this analysis need new evaluation pages.

| Domain in order of first abstention | Pages missed | Reference tokens per page | Trafilatura precision | Trafilatura recall |
| --- | ---: | ---: | ---: | ---: |
| 1 | 10 | 627–2,604 | 0.9883 | 0.9913 |
| 2 | 10 | 259–2,335 | 0.5832 | 0.9701 |
| 3 | 13 | 156–2,626 | 0.9031 | 0.9697 |

Trafilatura recovered most of the reference on all three groups. On the second domain, its output also included substantial extra text. A fallback that always returns the largest text region risks collecting unrelated material. Dragnet's scored pages all have article bodies, so this sample cannot measure false positives on pages without an article.

## Test layout markers separately from page controls

The [reader](../../src/article.blood) can discard an entire container when its class mentions a footer or sharing controls. The [diagnostic script](diagnostics.py) constructs ten local examples with invented text. Run it from the repository root using Python 3.12 and a trusted binary.

```sh
python3 -I -B benchmarks/unseen/diagnostics.py --spider ./spider
```

The frozen build kept plain and short stories, rejected five negative examples, and removed toolbar content from a mixed page. It missed the same two-paragraph article under either `layout-with-footer` or `story sharing-enabled`. These examples isolate one failure mechanism. They do not establish the cause of every recorded abstention.

For the next reader experiment, distinguish layout modifiers from explicit controls. Test whether a single headed article with multiple prose paragraphs can survive a weak ancestor marker. Keep excluding actual footers, navigation, comment threads, and sharing widgets. Track both missed articles and unwanted output on the constructed pages before measuring on a fresh domain split.
