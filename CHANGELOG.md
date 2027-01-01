# Blood Spider 0.47.0

## Recover an article inside a page-wide form

If `prose` returns an empty body on an older Web Forms page, [try the new reader](https://github.com/mstuart/blood-spider/blob/v0.47.0/docs/query.md#read-the-body-of-a-story). It can recover one dominant group of paragraphs and quotations when the page has a single postback form. Spider checks the hidden state field's name and type. It ignores the value and never submits the form.

Competing stories, controls inside the selected group or multiple forms can still leave you with no article. Compare the result with `spider markdown page.html --main` before processing an archive.

## Check the limits on mixed pages

On [388 known pages](https://github.com/mstuart/blood-spider/tree/v0.47.0/benchmarks/reader_throughput), the article reader returned Markdown for 380 pages, up from 377. All three gains came from the 97 pages used to investigate the problem. None of the other 291 pages changed. Five pages still yielded no story and three reached the Markdown depth limit.

Across all 388 pages, word F1 rose from 0.8188 to 0.8260. Trafilatura returned text on all 388 and scored 0.8623. Spider finished first in six paired rounds on the 97-page sample. Median proportional memory after two passes was 42.0 MiB for Spider, including the Python client, and 63.6 MiB for Trafilatura. These measurements reflect one host and include one empty Spider result.
