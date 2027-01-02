# Benchmark Blood Spider

[Score your own saved HTML](local_pages/). Compare Spider and Trafilatura on the same labeled files. Check word and four-token F1, empty answers, and failures for each reader.

[Compare the latest readers](reader_examples/LAYOUTS.md). See which article and mixed-page scores changed, what Spider missed on a first read, and how to regenerate the tables offline.

[Check which links belong in the answer](reader_examples/SUPPLEMENTS.md). See how one directory changed the average on an earlier build.

[Check whether a measurement kept its label](reader_examples/TERMS.md). Inspect all eleven answers that changed when the reader started keeping definition lists.

[See when to keep a linked description](reader_examples/CARDS.md). Compare article and mixed-page scores, memory and throughput. Inspect [the first results on twelve new examples](local_pages/editorial/).

[Decide when to retry an empty article](reader_examples/). Check the new loading layout, the combined reader’s scores on known pages and [the cost of opening a Python worker](reader_examples/#when-should-i-keep-a-python-worker-open).

[Compare 1,018 multilingual pages](reader_examples/RELEASE.md) by language. Review the two changed pages and check the cost of starting one CLI process per file.

[Choose which saved articles to review](reader_examples/REVIEW.md). Compare two ways to spend a 15-page review budget on 150 known articles.

[Check whether author profiles and reader replies belong in a story](wcxb/boundaries/). Compare the experimental reader with 0.70, Trafilatura and Go Readability.

[Compare Spider 0.70 with Trafilatura and Go Readability](regions/READERS70.md) on known articles and mixed pages. [Check three changes to batch processing](reader_throughput/FRAMES70.md) separately and together.

[Compare the 0.69 readers](regions/READERS69.md) on 775 articles and four mixed-page groups. Check which articles changed, where Trafilatura leads, and what the retry costs.

[Check the experimental stream retry](wcxb/guides65/STREAMS.md) against 775 known articles. The report includes an earlier regression, the corrected replay, and both readers’ empty replies.

For 0.68, [check whether the faster focus reader changed any answers](regions/READERS68.md). Compare two sets of 12 paired runs, review the cases where Trafilatura and Go Readability lead, and verify both ways of scoring empty articles.

For 0.67, [compare Spider with Trafilatura and Go Readability](regions/READERS67.md). Check the group scores, empty replies, page losses, throughput, and retained memory.

[Verify two runs on 92 other WCXB sites](wcxb/transfer/). The score interval includes zero.

Keep the [first comparison on 240 screened sites](wcxb/mixed_sites/) separate. We used those results to improve extraction in 0.67.

For 0.66, [compare 775 articles and two mixed-page samples](regions/READERS66.md). Check each article group separately, inspect the six empty answers, and reproduce the comparisons with Trafilatura and Go Readability.

For 0.65, [compare the readers across five workloads](regions/READERS65.md). See [why two articles came back](wcxb/guides65/) and how the extra checks affected elapsed time and retained memory.

For 0.64, [compare labeled articles and mixed layouts](regions/READERS64.md). See the paired results for Spider, Trafilatura, and Go Readability.

For 0.63, [compare the prose and focus readers](regions/PROSE.md) with Trafilatura and check prose scores against Go Readability.

For 0.62, [compare the prose and focus readers](regions/READERS.md). See the scores, timing, retained memory and page-level losses. [Rebuild the optional layout model](regions/FOCUS.md) from the screened training split.

For 0.61, [compare speed, memory, and accuracy with Trafilatura](reader_throughput/#how-does-061-compare-with-trafilatura), [compare XPath spacing and batch costs with lxml](xpath_spacing/), [check article extraction inside forms](postback_layouts/) and [measure a second read on empty results](prose_regions/#retry-empty-results-in-061).

For 0.60, [compare shared and pipe transfers](rolling_store/), [check labels after the last selector disappears](memory_labels/), [query column groups](optional_markup/#separate-column-groups) and [replay prose extraction](prose_regions/#what-changed-in-060).

For 0.59, [check earlier labels against a changed layout](memory_labels/) and [measure the cost of a title before a table](optional_markup/#how-does-a-title-affect-a-repaired-query). In a separate [historical news study](legacy_news/), Spider 0.58 returned no prose for 54 of 276 articles. Trafilatura returned no prose for one.

For 0.58, [check how many unverified prices escaped review](offer_wrappers/), [compare repeated table queries](optional_markup/#measure-repeated-table-queries) and [choose a reader for a mixed collection](prose_regions/). The reader comparison uses previously scored sites.

For 0.57, [compare CSS and XPath on 39 saved examples](optional_markup/#ignore-sample-links-and-separate-nested-prices). Check the timing repeats before budgeting for HTML repair. [Price checks](../scripts/inline_style.py) cover 33 inline styles across four extraction settings.

For 0.56, [check the three pages that changed](reader_throughput/#which-pages-changed-in-056). The reader returned text on all 388 development pages for the first time. Trafilatura still matched more of the reference text on average.

For 0.55, [check direct table rows with CSS and XPath](optional_markup/#separate-direct-rows-from-a-footer) and [compare ordered HTTP and HTTPS crawls with 94 failures](rolling_failures/#measured-results-for-055).

For 0.54, [compare headlines, article links and related panels](block_placement/#what-changes-with-the-headline-included), [see how table wrappers change two scores](reader_throughput/#how-much-did-table-wrappers-affect-the-score) or [check units in Word and cached results in Excel](office_values/).

For 0.53, [check the three improved articles and the remaining gaps](reader_throughput/#which-pages-improved-in-053) or [compare whitespace in highlighted files](numbered_code/#what-changes-with-highlighting).

For 0.52, [test whether reordered tables can return wrong values](header_controls/), [compare paragraph repair with Cheerio and lxml](optional_markup/#separate-prices-after-an-omitted-paragraph-end) and [check numbered files for lost whitespace](numbered_code/).

For 0.51, [compare ordered crawls with 94 failed requests](rolling_failures/) and [measure a retry on a queue of 49,152 tasks](frontier_retry/). The retry comparison includes the first call on an older database.

[Check the first results on 625 Russian articles](ispras/RESULTS.md) and [see what the prose readers lose when they remove navigation](daniel/LAYOUTS.md#which-words-did-0410-lose). To measure persistent crawling, [compare HTTPS queue workers](frontier_https/).

For 0.40, compare [crawl schedules with aiohttp and lxml](mixed_rolling/), [check how many TLS connections Spider reused](mixed_rolling/POOL.md) and [measure the change on older article layouts](daniel/LAYOUTS.md).

Compare the [article scores on 97 unfamiliar sites](publishers/RESULTS.md), the [first results against annotated HTML on 4,611 sites](regions/RESULTS.md), the [first results on 385 historical news sites](daniel/RESULTS.md) and the [first results on 147 mixed sites](webmain/PROSPECTIVE_RESULTS.md). The readers and weighting differ.

For 0.39, compare [prose on 191 publisher articles](publishers/PROSE.md) with [results on 1,171 older articles](daniel/PROSE.md). Check [large pages in a resident worker](reader_throughput/) and [1,000-page crawls against aiohttp and lxml](sustained_peer/).

For 0.38, [check the reference reader on 5,593 familiar pages](regions/REFERENCES.md), [compare resident readers](reader_throughput/) and [measure HTTPS response buffers](secure_frames/).

For 0.37, [check the layout changes on 5,593 known pages](regions/LAYOUTS.md), [compare four ways to call the Markdown reader](markdown_sessions/) and [test optional buttons in Chromium](css_selectors/#optional-buttons).

For 0.36, [compare fixed windows, shared connections and one connection per worker](scheduling/CONNECTIONS.md). Each crawl checks the output and the requests seen by a local HTTP server.

For 0.35, [compare the two journal formats](replay/MANIFEST.md), [see what the news preview filter removed](daniel/PREVIEWS.md) and [compare saved form controls and escaped identifiers with Chromium](css_selectors/#form-controls-and-escaped-identifiers).

For 0.34, [compare fixed and rolling HTTP on four workloads](scheduling/RESULTS.md). The 128 crawls use the same 0.33 binary and include separate pairs with memory sampling enabled.

For 0.33, [compare a scheduling prototype over 504 HTTP and HTTPS crawls](sustained/COMPARE.md), [see which links the Markdown reader dropped](webmain/PANELS.md) and [check XPath predicate order against lxml](../scripts/xpath_last.py).

For 0.32, [replay the 1,171 news articles](daniel/DEVELOPMENT.md), [check both collection modes on mixed pages](webmain/LISTINGS.md) and [test changes in form ownership](form_groups/#check-form-owners-and-named-regions).

For 0.31, [check list attributes against Chromium](css_selectors/#other-list-attributes) and [compare RSS and Atom links with feedparser](feed_bases/).

For 0.30, [compare rolling and fixed HTTP windows](rolling_buffer/RESULTS.md), [check which sidebar filters changed the output](webmain/COLUMNS.md) and [test named groups on older recordings](form_groups/).

For 0.29, [test Markdown structure with two parsers](markdown/) and [check which short passages returned](webmain/STRUCTURE.md).

For 0.28, [check both groups of known pages](webmain/FOLLOWUP.md), [compare XPath string predicates with Chromium and lxml](xpath_strings/), and [test form groups against older saved layouts](form_groups/).

For 0.27, [compare crawl time and memory across 144 runs](refill_memory/RESULTS.md) and [check the first results on 212 mixed pages](webmain/PROSPECTIVE_RESULTS.md).

For 0.26, [inspect the five changed Markdown results](webmain/REFINEMENT.md), [compare CSS with Chromium](css_selectors/) and [separate startup time from request scheduling](window_tail/).

For 0.25, [compare the two Markdown modes and article text](webmain/DEVELOPMENT.md), [check the original measurements](webmain/RESULTS.md), and [compare optional HTML repair with Cheerio and lxml](optional_markup/).

For 0.24, [check attribute decoding and generated paths](attributes/), [compare small HTTPS windows with aiohttp and lxml](poolstore/), and [review the mixed-page evaluation protocol](webmain/MEASUREMENT.md).

For 0.23, [check the changes on the same 295 articles](prospective/DEVELOPMENT.md). The first scores stay separate from this development replay.

For 0.22, [check the first comparison on 295 reserved articles](prospective/RESULTS.md). Trafilatura had higher mean word F1. Spider matched more articles exactly and left six empty.

For 0.22, [replay the 23 missing articles](unseen/body.md) and [compare extraction sessions with 0.21](indexing/) on grouped prices and a large saved layout.

For 0.21, [test a list that changes every five milliseconds](ticker/). The browser check compares live Spider and Playwright reads with Scrapling on captured HTML.

For 0.21, [compare repeated Python client calls with persistent extraction sessions and lxml](sessions/). The test verifies every price and field status before accepting a timing.

For 0.20, [compare ten readers on 10,000 titles and check the cost of price recovery](titles/). Spider had the lowest median on the title task. The custom in-process lxml reader was faster on the price task.

For 0.20, [check sibling positions against lxml](positions/). The comparison counts unsupported expressions separately from wrong matches. To reproduce the stale-value regression, run `python3 -I -B scripts/projected_text.py ./spider` on a locally built CLI.

For 0.19, [compare memory-backed HTTPS transfers with pipes and aiohttp](poolstore/) and [measure the precision and recall of optional control filtering](controls/). The directory scores use previously measured pages.

For 0.18, [compare the collection and article readers with Trafilatura](collections/) on 90 listings and collections from 88 separate domains. The collection reader recovered the most reference words and had lower precision than Trafilatura. The report includes the oversized input that Spider rejected.

For 0.17.1, [compare 288 HTTP and HTTPS crawls](sustained/) and [check how the article reader handles tables inside figures](figures/). The reader matched 3,677 more reference words and included 78 extra words across nine changed pages. All nine improved on word F1. These pages helped us develop the change.

The [reserved domain comparison](reserved/) checks both 0.16 and 0.15 against Trafilatura on 330 articles across 320 domains. Spider returned more exact articles but missed ten. All ten contribute zero to the primary score. A [subsequent replay](slots/) measured how many the revised reader recovered.

For 0.16, compare [one command per page with a persistent batch](checked/), [incremental and full queue exports](changes/), [memory and speed on sustained HTTP and HTTPS crawls](sustained/) and [article precision on repeated preview cards](cards/).

For 0.15, [compare field recovery](associations/) across grouped table columns and accessible labels. The [reader depth check](depth/) reports the cost of extracting more text on a noisy page. The [1,333-page replay](reader-0.15.0.json) tracks changes on the earlier article and snippet collections. These are regression checks. Use the first run on each collection to assess generalization.

For Spider 0.14, start with [150 new articles from WCXB](wcxb/), [492 previously scored Dragnet pages](unseen/diagnostics.md#replay-the-014-changes), [memory on large responses](bodies/) and [URL import costs](ingest/). Each benchmark includes its verification command.

The Spider 0.13 comparisons cover [request scheduling](windows/), [queue latency at one million URLs](scale/) and [article extraction on held-out domains](unseen/). The [release scorecard](reader-0.13.0.json) compares all 1,333 earlier pages with the archived reader, including the three changed snippets.

Use the [0.12 benchmarks](field/) for extraction, scheduling, browser costs, throughput, memory and recovery. See the [0.11 checks](iterations/) for selector and link batching.

The [five comparisons for 0.10](competition/) cover compact lists, custom links, article metadata, multilingual sitemaps and rendered Markdown tables.

The [five-library catalog comparison](catalog/) measures parsing and tree reuse separately. Every timed pass must reproduce all 200 labels.

The [journal export comparison](replay/) checks the output of 100 saved product pages against fresh local crawls. It separates the cost of recording the journal from its reuse.

Starting with 0.9, the native distribution workflow checks the packaged Linux x86-64 executable against all three pinned reader corpora before publishing. Download `reader.json` with the release or run `bash scripts/check_release.sh ARCHIVE NEW_JSON_FILE` from a checkout with Python 3.12, Go 1.23 or newer, and Git. The script downloads the pinned inputs. It compares complete UTF-8 output hashes and per-page statuses, including abstentions and errors. To review an intentional reader change, run the replay command below with `--candidate` and save its output outside the checkout. Check each changed page, status and aggregate score before updating the reference. Release builds always run the comparison against the checked-in reference. They reject an unexpected change, a changed failure map or a lower F1 on any of the three corpora.

Spider 0.7, 0.8 and 0.9 reproduced the full text and status of every Spider 0.6 run on all 1,333 pages. [Replay the reader](replay_reader.py) using the inputs from [the paired comparison](quality/) and [Readability](readability/). The executable hash will depend on your build. Use the pinned Python dependencies in `articles/requirements.txt`. Replace the sample paths with your corpus directories.

```sh
python -I -B benchmarks/replay_reader.py --spider ./spider \
  --articles /data/article-extraction-benchmark --snippets /data/trafilatura \
  --readability /data/go-readability/test-pages
```

For native selector performance, see [reusing a contract or document](../docs/prepared.md).

For Spider 0.6, start with the [fresh Readability fixtures](readability/) and [paired comparisons with Trafilatura](quality/). The latter includes a timing run that verifies the scored output on every pass.

For the original Spider 0.5 runs, see the [Scrapinghub article benchmark](articles/) and [multilingual snippet check](snippets/). The first compares word sequences on 181 pages. The second tests required and unwanted snippets on 1,018 different pages. Keep their scores separate.

The [sequential crawl benchmark](real_spider/) compares Blood Spider 0.4.0 and 0.3.0 with Scrapling's Spider scheduler on the same HTTP and HTTPS site. For batches of independent jobs, the [pipeline benchmark](throughput/) measures throughput and memory with and without persistent workers.

## Extraction accuracy

These offline tests run `extract --baseline … --recover-at 75` and score every export, including direct selector matches. A wrong export differs from the known answer or supplies a value where no unique valid answer exists. The last two columns distinguish valid values left for review from cases where leaving the field empty was correct. A witness is a second selector that checks the field's identity.

| Fixture | Reader | Correct | Wrong | Valid withheld | Correctly rejected |
| --- | --- | ---: | ---: | ---: | ---: |
| [24 price changes](../scripts/mutations.py) | 0.2.0 | 5 | 8 | 7 | 4 |
| 24 price changes | 0.3.0 | 10 | 0 | 3 | 11 |
| 24 price changes | 0.4.0 | 10 | 0 | 3 | 11 |
| [Catalog, no witnesses](catalog_drift.py) | 0.2.0 | 63 | 15 | 27 | 39 |
| Catalog, no witnesses | 0.3.0 | 87 | 0 | 9 | 48 |
| Catalog, no witnesses | 0.4.0 | 96 | 0 | 0 | 48 |
| Catalog, with witnesses | 0.2.0 | 63 | 9 | 33 | 39 |
| Catalog, with witnesses | 0.3.0 | 87 | 0 | 9 | 48 |
| Catalog, with witnesses | 0.4.0 | 96 | 0 | 0 | 48 |
| [Event schedules](schedules.py) | 0.2.0 | 6 | 3 | 7 | 0 |
| Event schedules | 0.3.0 | 4 | 0 | 12 | 0 |
| Event schedules | 0.4.0 | 12 | 0 | 4 | 0 |
| [Rail departures, no witness](departures.py) | 0.3.0 | 4 | 0 | 8 | 6 |
| Rail departures, no witness | 0.4.0 | 9 | 0 | 3 | 6 |
| Rail departures, with witness | 0.3.0 | 4 | 0 | 8 | 6 |
| Rail departures, with witness | 0.4.0 | 5 | 0 | 7 | 6 |
| Rail departures, no witness | 0.5.0 | 11 | 0 | 1 | 6 |
| Rail departures, with witness | 0.5.0 | 8 | 0 | 4 | 6 |
| Permuted table columns | 0.4.0 | 72 | 216 | 0 | 0 |
| Permuted table columns | 0.5.0 | 288 | 0 | 0 | 0 |

The 0.5 rail scores are regression checks. In the [table test](columns.py), we change the numbers, reverse three keyed rows and evaluate every permutation of four numeric columns with both CSS and XPath. With recovery off, Spider 0.5 withholds the 216 moved values. See [results by mode](columns.json). To test the current reader against a 0.4 recording, run `python3 benchmarks/columns.py ./spider --recorder ./spider-0.4.0 --check`. For separate comparisons run the script without `--check` and pass either version as the first argument.

The price, catalog, and schedule cases informed development of the [0.4 matcher](../docs/adaptive.md). Each catalog run checks 16 pages with three products and three fields each. Spider 0.4.0 recovered nine more values than 0.3.0 when the old selectors moved to a previous offer. Both schemas gave the same results in 0.4.0.

All 16 [event schedules](real_spider/schedules.md) contain a valid talk start time. Spider 0.4.0 returned 12 correct times and withheld four. Scrapling 0.5.4 with adaptive CSS returned six correct times, six wrong times, and four empty fields. All six wrong times came from direct selector matches.

The [rail departure comparison](real_spider/departures.md) uses 18 pages held back from development of the 0.4 matcher. Of 12 valid platform numbers, Spider 0.4.0 returned nine without a witness and five with one. Both configurations rejected all six cases without a unique valid answer. In the [four additional cases left for review](departures.json), the witness was missing, marked another platform, or matched multiple elements. These small synthetic tests cannot establish error rates on other sites.

To compare 0.3.0 and 0.4.0, extract the [0.3.0 executable](https://github.com/mstuart/blood-spider/releases/tag/v0.3.0) as `./spider-0.3.0` and keep 0.4.0 as `./spider`. Run these commands from the repository root with Python 3.11 or newer. To reproduce the older price, catalog, and schedule results, substitute the [0.2.0 executable](https://github.com/mstuart/blood-spider/releases/tag/v0.2.0) for 0.3.0 in the first three commands.

```sh
python3 scripts/mutations.py ./spider --before ./spider-0.3.0 --verbose
python3 benchmarks/catalog_drift.py --details ./spider-0.3.0 ./spider
python3 benchmarks/schedules.py ./spider-0.3.0 ./spider
python3 benchmarks/departures.py ./spider-0.3.0 ./spider
```

## Saved HTML

The table shows median milliseconds per document. Each warm cell includes 50 measured iterations. The last column includes five fresh processes. The [raw results](results.json) include all nanosecond samples, p95, input hashes, byte counts, and runtime versions.

| Library | 30 titles | 1,000 titles | 1,000 URLs | 30 titles, fresh process |
| --- | ---: | ---: | ---: | ---: |
| Blood Spider 0.4.0 | 0.0139 | 0.3564 | 0.4225 | 2.5775 |
| goquery 1.14.0 | 0.1508 | 4.8039 | 4.1685 | 7.3125 |
| lxml 6.2.1 | 0.2669 | 6.7478 | 8.5145 | 99.0387 |
| Scrapling 0.5.4 | 0.3065 | 7.3563 | 7.0929 | 213.2103 |
| Cheerio 1.2.0 | 2.1219 | 32.5213 | 25.2870 | 419.8581 |
| Beautiful Soup 4.15.0 with lxml | 2.2520 | 59.8636 | 56.7988 | 184.7956 |

[run.py](run.py) builds an HTML catalog containing accented text, HTML entities, repeated cards, and a decoy link outside the catalog. Every worker reads identical UTF-8 input. For each iteration it parses the document, evaluates `article.product a.title`, and collects the link text or decoded `href` strings in document order. The fixture uses a single text node in each link to avoid differences in how libraries process nested markup.

The Blood worker uses `spider.select_values` with bsoup 0.3.3. The Python drivers use `Selector.css`, `BeautifulSoup.select`, and `lxml.html.cssselect`. JavaScript uses Cheerio's default parser. Go uses goquery. All parsers use their normal library settings. Each can cache query compilation as its API allows. No worker reuses a parsed tree.

The warm timer starts after reading the input and stops before encoding JSON. The harness shuffles engine order with a fixed seed for five batches. Each batch starts a fresh worker, discards five warmups, and keeps ten samples. The runner checks the ordered array from **every** iteration, including warmups. The 95th percentile (p95) uses the nearest rank. Fresh-process timings include interpreter startup, imports, file I/O, one extraction, JSON serialization, and process exit. The parent validates after stopping the timer. Filesystem caches can stay warm between processes.

## Local HTTP crawl

| Stack | Median ms per crawl |
| --- | ---: |
| Blood Spider CLI 0.4.0 | 16.859 |
| net/http + goquery | 26.267 |
| urllib + Scrapling | 237.909 |
| fetch + Cheerio | 376.974 |

[crawl.py](crawl.py) serves a fixed, uncompressed site on an ephemeral loopback port. Each client reads the same permissive robots file, visits the index, discovers 24 pages, and visits them sequentially. The server closes each connection. The test rejects any difference in the 26 request paths, their order, or the 720 returned titles. After one discarded run per stack, it measures 11 fresh processes per stack in shuffled order. The [raw crawl data](crawl-results.json) includes every recorded time.

This is a comparison of complete example programs. Blood Spider runs `crawl --jobs 1 --delay-ms 0 --retries 0 --depth 1`, uses the native reactor for plain HTTP, enforces crawler policies, and emits JSONL records with diagnostics. The [other clients](loopback/) use their language's HTTP library, check the known robots response, and emit a JSON array of titles. The Python client uses Scrapling's parser with urllib. For main text, start with the [Scrapinghub article benchmark](articles/) and [multilingual snippet check](snippets/). The first compares word sequences on 181 pages. The second tests required and unwanted snippets on 1,018 different pages. Keep their scores separate.

The [sequential crawl benchmark](real_spider/) runs Scrapling's Spider scheduler. Process startup and output costs count in this experiment.

## Compare releases

These runs used the same fixture definitions. Each cell shows a median in milliseconds. The HTTP server closes each connection.

| Blood Spider | 1,000 titles | 1,000 URLs | HTTP crawl |
| --- | ---: | ---: | ---: |
| [0.1.0](baselines/v0.1.0/) | 0.5224 | 0.4934 | 368.871 |
| [0.2.0](baselines/v0.2.0/) | 0.3494 | 0.4170 | 16.755 |
| [0.3.0](baselines/v0.3.0/) | 0.3654 | 0.3699 | 18.165 |
| 0.4.0 | 0.3564 | 0.4225 | 16.859 |

Spider switched to native HTTP in 0.2.0. Separate runs on a shared host can vary even with identical code, so these measurements cannot isolate the effect of individual changes.

A [separate network test](../scripts/network.py) checks reuse across the robots request, redirect, and destination on a keep-alive server with curl absent. For each push and pull request, [the CI performance check](regression.py) repeats the two large selector cases and the crawl. It fails if a median exceeds both three times its checked-in reference and a floor of 1.5 ms for a selector or 100 ms for a crawl. This accommodates scheduling noise on hosted runners.

## Limits

These measurements came from one shared Linux x86-64 host reporting an AMD EPYC 9V74, Blood 0.0.27, Go 1.27.5, CPython 3.12.14, and Node.js 24.22.3. For 1,000 titles, Blood Spider 0.4.0 recorded a median of 0.3564 ms and a p95 of 0.5757 ms. Treat small differences cautiously. Network latency, persistent connections, browser rendering, selector complexity, malformed HTML, adaptive checks, session reuse, and parallel workloads can change the rankings.

## Reproduce the measurements

Install Blood 0.0.27, Clang 16 or newer, Git, Python 3.12, Node.js 24, Go 1.27.5, and curl 8.4 or newer. Run from the repository root on Linux. The Python and Go dependencies are only for benchmarking. Fetching dependencies requires internet access. The measured workloads use local data and loopback only.

```sh
blood pkg fetch
BLOOD_CC=clang blood build --release --frozen -o spider
cd benchmarks
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
npm ci --ignore-scripts
go mod download
BLOOD_CC=clang python run.py --out local-results.json
python crawl.py --out local-crawl.json
```

`python run.py --quick` validates outputs with fewer repetitions. The runner builds the native worker in a temporary copy of the package, replacing the CLI entry point while preserving dependency versions. Keep raw results with your report and record whether the host was under load.

To check the published results without measuring performance, run these commands from the repository root. They use only the Python standard library.

```sh
python3 benchmarks/verify.py
python3 benchmarks/spiders.py --verify
python3 benchmarks/workers.py --verify
```
