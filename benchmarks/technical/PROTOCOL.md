# Compare technical articles against the author's source

This pilot asks how much of a technical article each reader recovers, including subheadings, lists and code. The reference comes from the source Markdown before the site added navigation and page furniture. These sites and template families form a small convenience sample. Report each site separately. Do not infer a ranking across the web.

## Fix the candidate set

Use the commits in [sources.json](sources.json). Each deployment commit message must identify its paired source commit in full. Read the published HTML as a Git blob. Do not build the sites, run their code, follow links or load assets.

| Publisher | Candidate rule | License |
| --- | --- | --- |
| [Phoenix Code, core.ai](https://github.com/phcode-dev/docs/blob/d6f83cec40e70ce8df215f774644beafe141313c/README.md#license) | Dated directories immediately under `blog/` containing `index.md`. Pair by the explicit front matter slug with `blog/<slug>.html`. | [CC BY 4.0](https://github.com/phcode-dev/docs/blob/d6f83cec40e70ce8df215f774644beafe141313c/LICENSE) |
| [Surya Avala](https://github.com/suryaavala/suryaavala.github.io/blob/531cf571ce050afa51a4146e3d201bc90d8a03d1/README.md#license) | Direct `src/content/notes/*.mdx` sources paired with `notes/<stem>/index.html`. Include only notes that can be read as static Markdown. | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) for the prose |
| [Linux Foundation AgStack](https://github.com/agstack/docs/blob/8073ebdf691ff4274db359f7216877f8caddb9ab/README.md#license) | Only the two first-party guides `content/contributing/licensing.md` and `content/contributing/multi-repo.md`. Pair each with `contributing/<stem>/index.html`. | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |

Use all qualifying pairs. Record every exclusion. Exclude missing, duplicate or ambiguous pairings, paths outside the rules, source files or HTML over 4 MiB, invalid UTF-8, third-party material with separate rights, and non-static content. Keep originals, projected text and reader outputs outside Git. Give the source and published file paths for attribution. The public report contains measurements and digests only.

## Build the reference before running readers

Remove front matter and HTML comments, including excerpt markers. Use Markdown-It-Py 4.0.0 with CommonMark and tables. Include text in document order, with a space between blocks. Keep link text and inline and fenced code. Ignore image descriptions, URLs behind links and formatting. Exclude files with template directives, MDX imports, exports, expressions or embedded components outside code. Do not derive reference text from the HTML. A title supplied only by front matter is outside the reference. A reader can lose precision by including it.

Apply the [publisher screen](../publishers/screen.py), including the 36-token minimum, source support, canonical and registrable site checks and internal duplicate checks. Compare with all 15,030 earlier records, including exclusions, and reject known development sites. Record hashes, token counts and reasons. Repeat this step independently and compare manifests before measuring. Report an empty selection as a feasibility result. If only one site qualifies, report it alone.

## Compare readers offline

Freeze the manifest, evaluator and executable hashes before inspecting results. Use the released Spider 0.43.0 Linux x86-64 `prose --large-file` reader, Trafilatura 2.4.0 text without comments, and Mozilla Readability 0.6.0 with jsdom 31.3.0. Pass the same static UTF-8 HTML, without the publisher URL or network access. Use default parser settings, no site-specific rules and no fallback between readers. A missing result, rejection, timeout or error scores zero. Record statuses for every page. Limit each reader to ten seconds per page.

Use [the existing word normalization and F1](../webmain/run.py). Count token multiplicity. Report mean word F1 by site first and four-token F1 as a sequence check. Report page averages and the mean of site averages separately. Include wins, losses, ties and coverage. The candidate set has at most three sites, so omit confidence intervals and significance claims. Check the first results by replaying them before reviewing errors. Label every later use of these pages as development.
