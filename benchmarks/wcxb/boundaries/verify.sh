#!/bin/sh
# Run from the repository root. Uses saved counts and no network.
set -eu
sample=benchmarks/wcxb/boundaries
g=benchmarks/wcxb/guides65
sites=benchmarks/wcxb/mixed_sites
c=benchmarks/wcxb/readers64
R=benchmarks/regions
pin=b88acec9c4a058a658646dc522cff09445452e91d50f95d2f2516309664723c8
python3 -IBS "$g/article_next.py" --sha256 "$pin" --verify "$sample/articles.json" > /dev/null
python3 -IBS "$sites/next.py" --version 0.70.0 --after-sha256 "$pin" --verify "$sample/mixed.json" > /dev/null
python3 -IBS "$c/compare.py" --verify "$sample/replay.json" > /dev/null
python3 -IBS "$g/go_peer.py" --verify "$sample/go.json" --reference "$sample/replay.json" > /dev/null
python3 -IBS "$R/efficiency.py" --focus --reference "$R/focus69.json" --verify "$sample/efficiency.json" > /dev/null
python3 -IBS "$sample/check.py"
