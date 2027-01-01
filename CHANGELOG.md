# Blood Spider 0.55.0

## Try the CLI offline

Native downloads include the [examples](https://github.com/mstuart/blood-spider/tree/v0.55.0/examples). After extracting the archive, run `./spider test examples/regression.json` to check the saved page. Follow the [quickstart](https://github.com/mstuart/blood-spider/blob/v0.55.0/docs/pages/start.md) to catch a price that moved.

## Keep a footer total out of the last price

Use `--repair-html` with [saved CSS and XPath queries](https://github.com/mstuart/blood-spider/blob/v0.55.0/docs/query.md#keep-a-footer-total-out-of-the-last-price) when a table omits closing tags and puts its rows directly under `table`. In [26 checks](https://github.com/mstuart/blood-spider/tree/v0.55.0/benchmarks/optional_markup#separate-direct-rows-from-a-footer), repaired queries returned 26 exact answers, up from 10. Defaults stayed unchanged.

## Respect retry advice after an interrupted body

If an HTTPS response ends early after sending a 429 or 503 and a valid `Retry-After` header, Spider preserves the pause for that origin. It discards the incomplete body. An interrupted 200 response still counts as a failed request.

## Wait for the new list after a reload

Browser collection restarts the stability timer when a frame or page reloads at the same URL. Allow enough time for the replacement document to show the full list. A list that never settles before the deadline fails the collection.
