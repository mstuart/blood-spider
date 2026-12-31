#!/bin/sh
# An offline stand-in for the trusted CLI. Keep the worker itself as the
# direct child, even when a test needs to block for longer than the deadline.
[ "$#" = 4 ] && [ "$1" = batch ] && [ "$2" = extract ] && [ "$3" = --schema ] || exit 2
good='{"ok":true,"rows":[{"key":"A","ok":true,"data":{"x":"abc"},"status":{"x":"ok"}}]}'
failed='{"ok":false,"error":"no_rows"}'
case "$4" in
    "cumulative 0"|"cumulative 1"|"cumulative 2")
        for reply in "$good" "$failed" "$good"; do
            read -r page || exit 2
            printf '%s\n' "$reply"
        done
        read -r page && exit 2
        exit "${4#cumulative }" ;;
    extra-on-close) read -r page; echo extra ;;
    wrong-on-close) read -r page; exit 1 ;;
    startup) echo 'invalid schema' >&2; exit 2 ;;
    slow) exec sleep 10 ;;
    *)
        read -r page || exit 2
        case "$4" in
            no-newline) printf '%s' "$good" ;;
            extra) printf '%s\n' "$good" "$good" ;;
            bad-json) echo broken ;;
            encoding) printf '\377\n' ;;
            recovered) echo '{"ok":true,"rows":[{"key":"A","ok":true,"data":{"x":"abc"},"status":{"x":"recovered"}}]}' ;;
            stderr) printf '%17000s' x >&2 ;;
            stdout) exec head -c 67108865 /dev/zero ;;
            pid)
                printf '{"ok":true,"rows":[{"key":"%s","ok":true,"data":{"x":"abc"},"status":{"x":"ok"}}]}\n' "$$"
                exec sleep 10 ;;
            *) exit 2 ;;
        esac ;;
esac
