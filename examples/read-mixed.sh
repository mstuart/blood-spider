#!/bin/sh
# Read one saved HTML file. Keep broader Markdown separate from diagnostics.
set -u

if [ "$#" -ne 1 ] || [ ! -f "$1" ]; then
    printf '%s\n' 'Usage: sh examples/read-mixed.sh FILE.html' >&2
    exit 2
fi
case "$1" in
    /*) page=$1 ;;
    *) page=./$1 ;;
esac

spider=${SPIDER_BIN:-./spider}
"$spider" prose "$page" --markdown --large-file && exit 0
status=$?
if [ "$status" -ne 1 ]; then
    exit "$status"
fi

printf '%s\n' 'No prose found. Review the broader Markdown before importing it.' >&2
exec "$spider" markdown "$page" --main --large-file
