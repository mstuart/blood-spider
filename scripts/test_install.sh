#!/bin/sh
# Exercise install.sh from stdin with a local archive and no network access.
set -eu
installer=$(CDPATH= cd "$(dirname "$0")/.." && pwd)/install.sh
work=$(mktemp -d)
trap 'rm -rf "$work"' 0
cd "$work"
unset SPIDER_INSTALL_DIR
export HOME="$work/My Home" PATH="$work:$PATH"
release=$(sed -n 's/^version=//p' "$installer")
export release
cat > uname <<'SH'
#!/bin/sh
case "$1" in -s) echo "$system" ;; -m) echo "$machine" ;; esac
SH
cat > curl <<'SH'
#!/bin/sh
set -eu
while [ "$1" != --output ]; do shift; done
echo "$3" > requested
cp fixture.tar.gz "$2"
if [ "${curl_status:-0}" != 0 ]; then echo "curl failed" >&2; exit "$curl_status"; fi
SH
cat > spider <<'SH'
#!/bin/sh
[ "$1" = --version ] || exit 1
echo "spider ${reported:-$release}"
SH
chmod +x uname curl
tar -czf fixture.tar.gz spider curl
if command -v sha256sum >/dev/null; then
    checksum=$(sha256sum fixture.tar.gz)
else
    checksum=$(shasum -a 256 fixture.tar.gz)
fi

check_install() {
    export system=$1 machine=$2
    # Pin just this host's fixture so the wrong platform would fail verification.
    pin=$(echo "$3" | tr - _)
    sed "s/^$pin=.*/$pin=${checksum%% *}/" "$installer" > local.sh
    sh < local.sh > log
    [ "$(cat requested)" = "https://github.com/mstuart/blood-spider/releases/download/v$release/blood-spider-$release-$3.tar.gz" ]
    [ ! -e "${target%/*}/curl" ]
    [ "$("$target" --version)" = "spider $release" ]
}

expect_failure() {
    if sh < local.sh > log 2>&1; then
        echo "Unexpected installation success" >&2
        exit 1
    fi
    grep -q "$1" log || { cat log >&2; exit 1; }
    [ -z "$(find "$SPIDER_INSTALL_DIR" -name '.spider.*')" ]
}

target="$HOME/.local/bin/spider"
check_install Linux x86_64 linux-x86_64
grep -q 'export PATH=' log
check_install Linux x86_64 linux-x86_64
export SPIDER_INSTALL_DIR="$work/custom bin"
target="$SPIDER_INSTALL_DIR/spider"
check_install Linux aarch64 linux-arm64
check_install Darwin arm64 macos-arm64
echo 'unrelated' > "$target"
expect_failure 'Move .* aside'
[ "$(cat "$target")" = unrelated ]
mv "$target" other
ln -s missing "$target"
expect_failure 'Move .* aside'
[ -L "$target" ]
unlink "$target"
machine=x86_64 expect_failure 'Unsupported platform'
reported=0.0.0 expect_failure 'Expected spider'
curl_status=22 expect_failure 'curl failed'
echo broken > fixture.tar.gz
expect_failure 'SHA-256 mismatch'
[ ! -e "$target" ]
echo 'Standalone installer checks passed'
