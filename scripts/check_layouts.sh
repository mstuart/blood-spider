#!/usr/bin/env bash
# Check the additional Dragnet and WCXB regression sets with the unpacked release CLI.
set -euo pipefail
if [[ $# != 1 || ! -x $1 ]]; then
  echo "Usage: bash scripts/check_layouts.sh SPIDER" >&2
  exit 2
fi
work=$(mktemp -d)
trap 'python3 -c "import shutil, sys; shutil.rmtree(sys.argv[1])" "$work"' EXIT
rev=5d97da4c3c5cf775fa02794b84d31786b8d51d3a
for name in html meta; do
  curl --fail --location --silent --show-error --retry 3 --proto '=https' \
    "https://media.githubusercontent.com/media/dragnet-org/dragnet_data/$rev/data/$name.tar.gz" \
    -o "$work/$name.tar.gz"
done
# The reader verifies both LFS hashes before opening the archives.
python3.12 -I -B benchmarks/unseen/body.py --spider "$1" --dragnet "$work"

git init -q --bare "$work/wcxb"
git -C "$work/wcxb" fetch -q --depth 1 \
  https://github.com/Murrough-Foley/web-content-extraction-benchmark.git \
  c039d5ee9f5a3a984a0e167e63aacd04e76e78a9
python3.12 -I -B benchmarks/prospective/development.py --replay "$1" --wcxb "$work/wcxb"
python3.12 -I -B benchmarks/figures/run.py --replay "$1" --wcxb "$work/wcxb"
python3.12 -I -B benchmarks/collections/run.py --replay "$1" --wcxb "$work/wcxb"
python3.12 -I -B benchmarks/controls/run.py --replay "$1" --wcxb "$work/wcxb"
