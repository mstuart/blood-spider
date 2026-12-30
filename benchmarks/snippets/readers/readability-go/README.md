# Reproduce the Go Readability comparison

The driver uses [Readeck Go Readability v2.1.3](https://codeberg.org/readeck/go-readability/src/tag/v2.1.3), the successor recommended by [go-shiori](https://github.com/go-shiori/go-readability#readme). It calls `readability.FromReader` with the default parser and a nil page URL. It returns the article body's plain text through `Article.RenderText`, the renderer the upstream CLI uses. It never loads subresources or executes JavaScript.

## Build and prepare the files

Start in `benchmarks/snippets/readers/readability-go` with Go 1.27.5, Python 3.12, Git and a POSIX shell. The setup commands need network access. If you have already run the shared `inputs.py`, reuse its output directory as `$work/pages` and skip the Git and Python commands.

```sh
work=$(mktemp -d)
CGO_ENABLED=0 go build -mod=readonly -trimpath -buildvcs=false -o "$work/readability-go" .
go mod verify
git init -q "$work/corpus"
git -C "$work/corpus" fetch --depth 1 https://github.com/adbar/trafilatura.git e61339457c096b7efb090dc22ea6fd543a73b4e6
python3.12 -m venv "$work/env"
"$work/env/bin/python" -m pip install -r ../../../articles/requirements.txt
"$work/env/bin/python" -I ../inputs.py "$work/corpus" "$work/pages"
```

## Extract offline

Run the binary directly with no network connection. The recorded run used Linux with `strace` to block socket creation and log any network calls.

```sh
strace -f -qq -e trace=network -e inject=socket:error=EPERM -o "$work/network.log" \
  "$work/readability-go" "$work/pages" "$work/issues.json" > "$work/output.json"
```

On a disconnected machine without `strace`, run the second line alone. Keep the resulting page text local. The driver reads `0.html` through `1017.html` in numeric order and writes one JSON array of 1,018 strings. It stops if a file is missing or contains invalid UTF-8. A missing article node, parser error, or rendering failure contributes an empty string. The `empty` list includes whitespace-only results and failures. The `errors` object records failures by zero-based page index.

The recorded run returned empty text at indices 744 and 875. Index 744 was the only error (`failed to parse input: transform: short internal buffer`). The library's default HTML reader performs its own character encoding detection even on the shared UTF-8 files. The driver preserves this behavior and does not retry with another parser.
