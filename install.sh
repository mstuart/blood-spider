#!/bin/sh
# Install the native Blood Spider CLI for the current user.
set -eu

version=0.70.0
linux_x86_64=fa51c4eca3cc4880845e60e38e3d20ef25708514e5f91c8eb36a4dd4f99f45a7
linux_arm64=023575ffb0fda6f33c105007dc2c052ae8415ca7a8f36aa788719e90da4d9856
macos_arm64=a10abba6e4f9c80355c91097d1f2f56972c78261697e750c74bd1aff13672740

fail() {
    printf 'install.sh: %s\n' "$1" >&2
    exit 1
}

install_spider() {
    host="$(uname -s)-$(uname -m)"
    case "$host" in
        Linux-x86_64) platform=linux-x86_64; expected=$linux_x86_64 ;;
        Linux-aarch64|Linux-arm64) platform=linux-arm64; expected=$linux_arm64 ;;
        Darwin-arm64) platform=macos-arm64; expected=$macos_arm64 ;;
        *) fail "Unsupported platform $host. See https://github.com/mstuart/blood-spider/releases" ;;
    esac

    bin=${SPIDER_INSTALL_DIR:-"$HOME/.local/bin"}
    case "$bin" in /*) ;; *) bin=$PWD/$bin ;; esac
    mkdir -p "$bin"
    work=$(mktemp -d "$bin/.spider.XXXXXXXX")
    trap 'rm -rf "$work"' 0
    trap 'exit 1' HUP INT TERM

    url="https://github.com/mstuart/blood-spider/releases/download/v$version"
    archive="$work/archive.tar.gz"
    curl -q --fail --silent --show-error --location --proto '=https' \
        --output "$archive" "$url/blood-spider-$version-$platform.tar.gz"
    if command -v sha256sum >/dev/null 2>&1; then
        actual=$(sha256sum < "$archive")
    elif command -v shasum >/dev/null 2>&1; then
        actual=$(shasum -a 256 < "$archive")
    else
        fail "Install sha256sum or shasum to verify the download."
    fi
    [ "${actual%% *}" = "$expected" ] || fail "SHA-256 mismatch for $platform."
    tar -xzf "$archive" -C "$work" spider
    chmod 755 "$work/spider"
    reported=$("$work/spider" --version) || fail "Could not run spider --version."
    [ "$reported" = "spider $version" ] || fail "Expected spider $version, got $reported."

    # A hard link publishes the verified file atomically without replacing a command.
    target="$bin/spider"
    if [ -L "$target" ] || [ -e "$target" ]; then
        [ ! -L "$target" ] && [ -f "$target" ] && [ -x "$target" ] && cmp -s "$work/spider" "$target" ||
            fail "Move $target aside or set SPIDER_INSTALL_DIR to another directory."
    else
        ln "$work/spider" "$target"
    fi
    printf 'Installed %s at %s\n' "$reported" "$target"
    if [ "$(command -v spider || :)" != "$target" ]; then
        if [ -z "${SPIDER_INSTALL_DIR:-}" ]; then
            printf '%s\n' 'Run this command to add spider to your PATH' '  export PATH="$HOME/.local/bin:$PATH"'
        else
            printf 'Put %s first on your PATH to run spider.\n' "$bin"
        fi
    fi
}

install_spider
