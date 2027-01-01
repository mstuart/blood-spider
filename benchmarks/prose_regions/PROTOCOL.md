# Compare prose extraction on mixed layouts

Use every one of the 5,593 pages from 4,611 sites in the [region study](../regions/PROTOCOL.md). The same sites informed earlier Spider development. This comparison measures how reader choice affects those pages. It cannot estimate accuracy on unfamiliar sites.

## Freeze the comparison

- Reuse the [screened records](../regions/manifest.json), cleaned HTML, annotated main-region text and token projection. Check the corpus digest, input commitments and source order. Keep the dataset local.
- Run Spider 0.56.0 (SHA-256 `533f2d7e331d40f7eeea5bf9003060a470d589cf6d558eb40787a013f43911df`) twice per page. Invoke `prose FILE --markdown --large-file` first, then add `--include-title`. Use a fresh process and a 30-second limit per invocation, offline and without a URL or site settings.
- Compare both modes with the archived Spider 0.38.0 `markdown FILE --main --large-file` and Trafilatura 2.4.0 Markdown results. Rebuild the former from the [saved changes](../regions/references.json) against the [first run](../regions/results.json). Compare title inclusion directly with plain prose too. Do not choose a mode per page.
- Record empty, error and timeout outcomes as zero. Count exit 1 with blank stdout as empty. Abort on launch, decoding or input errors. Report interruptions and keep the first complete measurement.

## Measure retained text

Take word F1 per page against all annotated regions. Average pages within each site, then weight every site equally. Use this as the primary score. Also report four-token sequence F1, unweighted page means, better, worse and equal counts, statuses, zero-token counts and results by annotated layout. These labels reward text outside articles on many pages. They do not measure Markdown structure, metadata quality, speed or memory.

Publish hashed page keys, token and match counts, statuses, output digests, summaries and input commitments. Verify the saved arithmetic without source pages. During a replay compare all counts, statuses and output hashes, even if a new executable has a different version.
