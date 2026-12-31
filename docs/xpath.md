# Evaluate XPath 1.0

Use `spider xpath` for mixed projections, axes, predicates, text nodes and scalar expressions. The command runs Python 3 and lxml in a separate process. For repeated queries inside Blood or a schema, [the native selector engine](query.md) handles a smaller XPath subset without starting Python.

## Read values from HTML

Use a virtual environment so the `python3` on your path can import lxml in isolated mode. On Windows, make sure the executable is available as `python3`.

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install lxml==6.2.1
./spider xpath examples/original.html --xpath '//h1 | //span[@itemprop="price"]'
./spider xpath examples/original.html --xpath 'count(//article)'
```

The first command that reads HTML returns `["Field Notes","29.00"]`. The second returns `1.0`. XPath uses the document as its context. For an HTTP URL, Spider applies the same [network rules](pages/api.md#network-and-crawl-options) as `fetch`. Pass `--output FILE` to save the JSON.

An element contributes its XPath string value, including descendant text. An attribute or text node contributes a string. A namespace node contributes a prefix and URI pair. An empty node set produces `[]` and exit code `1`. Scalar expressions return a JSON string, boolean or number with exit code `0`, even for `false` and `0`. Nonfinite results use the strings `"nan"`, `"inf"` and `"-inf"`.

## Read an XML namespace

Save this UTF-8 document as `feed.xml`.

```xml
<feed xmlns="urn:books"><book price="10"/><book price="25"/></feed>
```

```sh
./spider xpath feed.xml --xml --xpath 'sum(//default:book/@price)'
```

Expect `35.0`. Root namespace declarations supply prefixes for the expression. Use `default` for a root default namespace. XML mode rejects DTDs and turns off external entity resolution. It cannot run a renderer. Use local files for XML documents served with a content type that the normal HTML fetcher rejects.

## Handle errors

The adapter receives the expression and document as data on stdin. It accepts up to 2 MiB of input, 8 KiB of expression text, 10,000 nodes and 4 MiB of JSON, with a 10-second process timeout. Supply trusted expressions. Python isolation keeps user startup paths out of module resolution. It does not sandbox native parser code.

Exit code `2` means an invalid expression or document, a limit violation, a missing dependency or another operational error. Check the interpreter with `python3 -I -c 'import lxml.etree'`. Blood callers can use `spider.xpath_json(input, expression, xml)` with `std.sys.Process`.
