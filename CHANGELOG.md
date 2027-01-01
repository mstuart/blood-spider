# Blood Spider 0.57.0

## Keep examples out of extracted links

Use [`--repair-html` on a saved page](https://github.com/mstuart/blood-spider/blob/v0.57.0/docs/query.md#repair-common-html-omissions-in-saved-pages) when a text field contains sample markup. The repaired reader keeps that markup as text. It also separates prices when a table omits the ends of both a paragraph and its cell. Both CSS and XPath returned [39 of 39 expected answers](https://github.com/mstuart/blood-spider/tree/v0.57.0/benchmarks/optional_markup#ignore-sample-links-and-separate-nested-prices), up from 12. Leave the option off to keep the previous results.

## Review a price that became inactive

Spider checks inline styles for hidden or crossed-out amounts even when a color precedes `line-through`. The [33 examples](https://github.com/mstuart/blood-spider/blob/v0.57.0/scripts/inline_style.py) include reordered declarations, escaped names and comments. All 132 field checks matched the expected outcome, up from 44. For classes and external stylesheets, inspect the rendered page.

## Avoid repeating a failed middleware call

If a queue middleware hook raises `TimeoutError`, `ConnectionResetError` or `BrokenPipeError`, the worker records a middleware failure and ends that seed. Check whether the hook already wrote any data before submitting it again. [Worker deadlines](https://github.com/mstuart/blood-spider/blob/v0.57.0/docs/pipeline.md) still follow the retry policy.
