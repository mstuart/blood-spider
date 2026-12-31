#!/usr/bin/env bash
# Replay the built Linux archive. Corpus files remain outside the source tree.
set -euo pipefail
if [[ $# != 2 || ! -f $1 || -e $2 ]]; then
  echo "Usage: bash scripts/check_release.sh LINUX_ARCHIVE NEW_JSON_FILE" >&2
  exit 2
fi
archive=$1
output=$2
work=$(mktemp -d)
trap 'python3 -c "import shutil, sys; shutil.rmtree(sys.argv[1])" "$work"' EXIT
tar -xzf "$archive" -C "$work" spider
# Run the labeled cases against this exact build before publishing anything.
python3 -B benchmarks/verify.py
python3 -B benchmarks/check_extraction.py "$work/spider"
python3 -I -B scripts/projected_text.py "$work/spider"
python3 -I -B scripts/form_labels.py "$work/spider"
python3 -I -B scripts/form_labels.py "$work/spider" --enclosed
python3 -I -B benchmarks/form_groups/run.py "$work/spider"
python3 -I -B benchmarks/form_groups/aria.py "$work/spider"
python3 -I -B scripts/batch_extract.py "$work/spider"
python3 -I -B scripts/frontier_release.py "$work/spider"
python3 -I -B scripts/reader_file.py "$work/spider"
python3 -I -B scripts/main_markdown.py "$work/spider"
python3 -I -B scripts/rolling.py "$work/spider"
python3 -I -B scripts/repair_html.py "$work/spider"
python3 -I -B scripts/filter_controls.py "$work/spider"
python3.12 -m venv "$work/python"
py=$work/python/bin/python
"$py" -m pip install --disable-pip-version-check --only-binary=:all: -r benchmarks/articles/requirements.txt -r benchmarks/markdown/requirements.txt
"$py" -I -B benchmarks/markdown/check.py "$work/spider"
"$py" -I -B scripts/xpath_positions.py "$work/spider"
"$py" -I -B scripts/xpath_removed.py "$work/spider"
"$py" -I -B benchmarks/positions/verify.py
"$py" -I -B benchmarks/attributes/check.py "$work/spider"
git init -q "$work/articles"
git -C "$work/articles" fetch -q --depth 1 https://github.com/scrapinghub/article-extraction-benchmark.git 4a3bc979f76c0df73cb95fe272e2fc1b96f9f010
git init -q "$work/snippets"
git -C "$work/snippets" fetch -q --depth 1 https://github.com/adbar/trafilatura.git e61339457c096b7efb090dc22ea6fd543a73b4e6
module=codeberg.org/readeck/go-readability/v2@v2.1.3
go mod download "$module"
"$py" -I -B benchmarks/replay_reader.py --spider "$work/spider" --articles "$work/articles" \
  --snippets "$work/snippets" --readability "$(go env GOMODCACHE)/$module/test-pages" > "$work/report.json"
bash scripts/check_layouts.sh "$work/spider"
cp "$work/report.json" "$output"
cat "$output"
