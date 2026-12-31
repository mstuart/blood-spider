#!/bin/sh
# Stand in for one "spider crawl" process. The URL path selects a scenario.
[ "$1" = crawl ] && [ "$3" = --stream ] && [ "$4" = --depth ] && [ "$6" = --limit ] || exit 2
url=https://example.test/
seed='{"url":"https://example.test/","html":"hello","status":200,"depth":0}'
item='{"url":"https://example.test/a","html":"item","status":200,"depth":1}'
case "${2#"$url"}" in
    schedule|http://example.test/schedule)
        target=$2
        shift 7
        IFS='|'
        printf '{"url":"%s","html":"%s","status":200,"depth":0}\n' "$target" "$*" ;;
    defaults) [ "$#" = 7 ] && [ "$5" = 2 ] && [ "$7" = 50 ] || exit 2; echo "$seed" ;;
    empty) exit 0 ;;
    malformed) echo broken ;;
    encoding) printf '\377\n' ;;
    duplicate-field) echo "{\"depth\":0,${seed#?}" ;;
    array) echo '["https://example.test/","hello",200,0]' ;;
    wrong-type) echo '{"url":"https://example.test/","html":"hi","status":true,"depth":0}' ;;
    extra) echo "{\"debug\":true,${seed#?}" ;;
    depth) echo "$item" ;;
    missing) echo '{}' ;;
    other) echo '{"url":"http://example.test/","html":"hi","status":200,"depth":0}' ;;
    fragment) echo '{"url":"https://example.test/#x","html":"hi","status":200,"depth":0}' ;;
    partial) echo '{"url":"https://example.test/","html":"hi","status":206,"depth":0}' ;;
    frame) head -c 13631488 /dev/zero; exec sleep 10 ;;
    stderr) head -c 1048577 /dev/zero >&2; exec sleep 10 ;;
    html) printf '{"url":"%s","html":"%2097153s","status":200,"depth":0}\n' "$url" x ;;
    blocked) printf x; exec sleep 10 ;;
    exit-wait) exec 1>&- 2>&-; exec sleep 10 ;;
    failed) echo "$seed"; exit 1 ;;
    diagnostic) echo "$seed"; echo 'failed fetch' >&2; exit 2 ;;
    broken) echo "$seed"; echo broken ;;
    unterminated) echo "$seed"; printf %s "$item" ;;
    duplicate) echo "$seed"; echo "$seed" ;;
    skipped) echo "$seed"; echo '{"url":"https://example.test/b","html":"x","status":200,"depth":2}' ;;
    pair) printf '%s\n%s\n' "$seed" "$item" ;;
    pid)
        printf '{"url":"%s","html":"%s","status":200,"depth":0}\n' "$url" "$$"
        exec sleep 10 ;;
    large)
        printf '{"url":"%s","html":"%s","status":200,"depth":0}\n' "$url" "$$"
        i=0
        while [ "$i" -lt 65 ]; do
            printf '{"url":"%s%s","html":"%1048576s","status":200,"depth":1}\n' "$url" "$i" x
            i=$((i + 1))
        done ;;
    *) exit 2 ;;
esac
