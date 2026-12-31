# Blood Spider 0.35.0

## Back up a journal before you resume

A change to the saved cursor could silently skip a pending URL. Spider now verifies a checksum over the manifest before exporting rows or resuming requests. Version 2 journals remain readable. The next commit writes version 4, which older clients reject. [Copy the directory first](https://github.com/mstuart/blood-spider/blob/v0.35.0/docs/journal.md#resume-a-journal-from-an-earlier-version) if you may need to roll back. Offline export leaves it unchanged.

## Detect a recycled ARIA grid cell

If a selector points at a different column after the headings move, Spider withholds the value. [Check the heading and review the new layout](https://github.com/mstuart/blood-spider/blob/v0.35.0/docs/adaptive.md#detect-a-recycled-aria-grid-cell) before approving another recording.

## Query saved HTML

- [Match an ID that ends in a space](https://github.com/mstuart/blood-spider/blob/v0.35.0/docs/query.md#use-identifiers-copied-from-a-browser) without losing the escaped character.
- Use `:indeterminate` for unselected radio groups and progress bars without a value. Use `[indeterminate]` for the literal attribute. [See how this affects checkboxes](https://github.com/mstuart/blood-spider/blob/v0.35.0/docs/query.md#match-indeterminate-controls-in-saved-html).

## Keep unrelated headlines out of a story

The article reader can [separate repeated linked previews from the story](https://github.com/mstuart/blood-spider/blob/v0.35.0/docs/articles.md#separate-a-story-from-linked-previews). Check news roundups before importing them. Some lists belong in the article.

[Review the lost and retained matches on 23 changed news pages](https://github.com/mstuart/blood-spider/blob/v0.35.0/benchmarks/daniel/PREVIEWS.md) and [compare recording and replay times on 100 products](https://github.com/mstuart/blood-spider/blob/v0.35.0/benchmarks/replay/MANIFEST.md).
