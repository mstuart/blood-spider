# Reuse contracts and documents in Blood

Use a `PreparedContract` when you read the same fields from many pages. Use a `Document` when you need several results from one page. You can combine them. For a single extraction, `spider.extract(html, contract, [])?` still works.

## Check a price and read a heading

This [consumer test](../examples/client/prepared_tests.blood) uses Blood 0.0.27 and the `spider` package. The first page supplies a verified baseline. On the second page, the CSS selector finds an old price and the witness finds a different price. The heading is still available, but the price needs review.

```blood
namespace examples

test "check a price and read a title from the same document" {
    let schema = r#"{"fields":[{"name":"price","css":".price","type":"number","witness":"[itemprop=price]"}]}"#
    let plan = spider.parse_prepared(schema)?
    let original = "<b class=price itemprop=price>29.00</b>"
    let saved = plan.extract(original, [])?
    assert spider.verified(saved.view_of())

    let html = "<h1>Field Notes</h1><s class=price>49.00</s><b itemprop=price>29.00</b>"
    let doc = spider.Document.parse(html)?
    let rows = doc.extract(plan, saved.view_of())?
    assert doc.article()?.title == "Field Notes"
    assert rows[0].fields[0].status == "conflict"
    assert !spider.verified(rows.view_of())
}
```

`spider.parse_prepared(text)?` validates the same strict JSON as `parse_contract` and reports `InputError`. If you already have a `Contract`, call `spider.prepare(contract)?` instead. It reports `ExtractError`. Both compile the row, field, and witness selectors once. `plan.contract()` returns a separate copy you can pass to `export_rows`.

## Choose what to reuse

| Task                                  | Given HTML                                      | Given a `Document`                      |
| ------------------------------------- | ----------------------------------------------- | --------------------------------------- |
| Check one value per field in each row | `plan.extract(html, baseline)?`                 | `doc.extract(plan, baseline)?`          |
| Allow [recovery](adaptive.md)         | `plan.recover(html, baseline, minimum)?`        | `doc.recover(plan, baseline, minimum)?` |
| Check [approved layouts](memory.md)   | `spider.extract_memory(html, memory, minimum)?` | `doc.extract_memory(memory, minimum)?`  |
| Return every match in document order  | `field.select_values(html)?`                    | `doc.select(field)?`                    |

For the last row, prepare a direct selector with `spider.prepare_field(spider.Field { name: "link", css: "a::attr(href)", kind: "url" })?`. Direct selectors reject witnesses. Use a contract to check one match against independent evidence.

Pass `[]` for the first extraction. Each later call takes its own baseline. Plans retain no pages, rows, or recovery decisions. Recovery requires verified rows, matching keys, and a threshold from 75 through 100. With layout memory, pass `0` for review only. A `recovered` finding still makes `spider.verified` return `false`.

`doc.article()`, `doc.discover()`, `doc.jsonld(type_name)`, and `doc.markdown()` share the same read-only HTML tree as [queries](query.md). `Document.without(html, css)` removes matching subtrees before any reader runs. Removing `script` also removes inline JSON-LD. The 2 MiB input and 100,000 descendant limits apply when you create the document. Each reader still applies its own limits and builds a fresh result.

## Measure repeated reads

Run `python3 benchmarks/prepared.py` from the repository root after fetching the locked dependencies. The [native benchmark](../benchmarks/prepared.blood) compares `extract` with a prepared contract, then compares separate article, discovery, JSON-LD, and Markdown calls with one parse per page. Both extraction paths parse each page. The timer excludes contract setup, file reads, and output checks. Every iteration compares complete rows and serialized reader results.

These are local median times in microseconds for 100 paired iterations after 10 warmups. The run used a Blood 0.0.27 release build on a shared Linux x86-64 host with an AMD EPYC 9V74. The first two inputs are saved examples. The catalog contains 100 generated product cards.

| Input           | Extract | Prepared contract | Four separate reads | One document, four reads |
| --------------- | ------: | ----------------: | ------------------: | -----------------------: |
| `original.html` |   16.76 |             13.09 |               41.45 |                    23.46 |
| `article.html`  |   10.98 |             10.22 |               54.33 |                    34.54 |
| `catalog.html`  |  418.08 |            400.55 |              766.35 |                   671.79 |

The catalog spends most of its extraction time outside selector compilation. Measure your own pages before estimating throughput. These timings exclude network requests and browser rendering.
