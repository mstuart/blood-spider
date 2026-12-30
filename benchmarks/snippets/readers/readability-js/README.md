# Mozilla Readability comparison

[extract.mjs](extract.mjs) runs Mozilla Readability 0.6.0 with jsdom 31.3.0 on the same 1,018 saved HTML documents as the Blood Spider 0.5.0 multilingual snippet benchmark. It returns the parser's `textContent` unchanged. Any scoring and text normalization happen separately.

## Reproduce the extraction

Run these commands from this directory on Linux with Node.js 24.22.3, npm 11.19.1, Python 3.12, and Git. Replace `/path/to/blood-spider` with the absolute path to the Blood Spider 0.5.0 source tree. The setup uses the network to fetch the corpus and install dependencies. All generated files stay in a temporary directory.

```sh
spider=/path/to/blood-spider
work=$(mktemp -d)
cp package.json package-lock.json extract.mjs prepare.py "$work/"
cd "$work"
npm ci --ignore-scripts --no-audit --no-fund
python3 -m venv venv
venv/bin/python -m pip install -r "$spider/benchmarks/articles/requirements.txt"
git clone --no-checkout https://github.com/adbar/trafilatura.git corpus
git -C corpus checkout --detach e61339457c096b7efb090dc22ea6fd543a73b4e6
```

The remaining commands run offline. [prepare.py](prepare.py) calls Spider's `benchmarks/snippets/run.py` corpus loader, which verifies the pinned corpus fingerprint and sorts entries by URL. Trafilatura 2.4.0's `decode_file` decodes the source bytes before the script writes each UTF-8 file.

```sh
venv/bin/python prepare.py "$spider" corpus pages
node extract.mjs pages outputs.json issues.json
```

The driver reads `0.html` through `1017.html` in numeric order. Four worker threads each create a fresh DOM for every page. No page URL is supplied. jsdom uses its default `about:blank` location with page scripts, resource loading, and visual rendering disabled. The driver calls `new Readability(document).parse()` with default options and closes the DOM after each extraction.

`outputs.json` holds 1,018 strings in input order, even if the workers finish out of order. A null parse or exception produces an empty string. In `issues.json`, `failures` lists indices where extraction threw, and `empty` lists all blank results, including failures. Both lists use zero-based indices. Keep the input HTML and extracted text local.

## Check the recorded run

The driver returned 1,018 strings with no extraction errors and two empty results at indices 85 and 875. The SHA-256 of the UTF-8 JSON array, including the final newline, was `6a8e3c5e97c00ad03aa8679f79c636bb6c794ca6ee5759421c0ffba43fa677dc`. A Linux system call trace across the four workers recorded no `connect`, `sendto`, or `sendmsg` calls during extraction.
