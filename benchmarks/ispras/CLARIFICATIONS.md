# How we interpret the Russian annotations

We checked the archive and the annotation format after [registering the protocol](https://github.com/mstuart/blood-spider/commit/e19b5e2) and before selecting the pages or running readers.

## Confirm the input

We downloaded [russian.json](https://nextcloud.ispras.ru/index.php/s/fHgbox8mZYkQkew/download) twice between 13:08:48 and 13:09:41 UTC on December 31, 2026. Both downloads had 186,622,332 bytes and SHA-256 `2885afa56b8bcf9c88809f7c19e484d8160c96aa4c65cfa48e972b08b2bb8c6a`. The server returned HTTP 200, content type `text/plain;charset=UTF-8`, ETag `"87e2d666bd331821b9982e13b3b0e673"` and last modified time July 15, 2024 at 17:27:25 GMT.

The JSON array has 722 records with distinct IDs and URLs. Each record has its original HTML and a list of labels. Use its zero-based position to compute the anonymous key, SHA-256 of `ispras/` followed by the decimal index.

## Reconstruct each reference

The archive stores the guideline's **Текст** category as **text**. Each of the 4,862 annotations names one category in `hypertextlabels`. Use only the 919 annotations whose category equals `text` after trimming whitespace and folding case. Six records have no body label. The separate subtitle and title categories do not count.

Use `globalOffsets.start` and `globalOffsets.end` as integer positions for ordering and overlap checks. Interpret the end as exclusive. All 919 spans start at or above zero, end after the start and have nonblank text. In 715 cases the difference between endpoints differs from the length of the string in both Unicode code points and UTF-16 units. Use the supplied annotation text as written. Do not slice the HTML or calculate endpoints from the string length.

Collapse duplicates only if the positions and text agree. Reject the page for any other overlap or malformed body span. Keep adjacent spans, order them by start and join the original strings with a single newline.

For the primary paired interval, sort the within-site mean differences numerically before resampling. The two order statistics in the protocol have zero-based indices 249 and 9,749.

## Source

Maksim Varlamov, Denis Galanin, Pavel Bedrin, Sergey Duda, Vladimir Lazarev and Alexander Yatskov. [A Dataset for Information Extraction from News Web Pages](https://doi.org/10.1109/ISPRAS57371.2022.10076872). 2022 Ivannikov Ispras Open Conference, pp. 100–106.
