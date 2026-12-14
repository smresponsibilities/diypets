#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
export FIXTURES="$tmp/fixtures"
mkdir -p "$FIXTURES" "$tmp/mock"
cat > "$tmp/mock/curl" <<'MOCK'
#!/usr/bin/env bash
set -euo pipefail
[[ "$1" == -fsSL && "$3" == -o ]] || exit 1
cp "$FIXTURES/$(basename "$2")" "$4"
MOCK
cat > "$tmp/mock/uname" <<'MOCK'
#!/usr/bin/env bash
case "$1" in
  -s) echo "$MOCK_OS" ;;
  -m) echo "$MOCK_ARCH" ;;
  *) exit 1 ;;
esac
MOCK
# The cross-platform download/asset fixtures below are shell scripts, not
# release ELF binaries. Stub only ldd in this synthetic test; the separate
# test_unix_installer.py exercises real ELF dependency checks on Linux.
cat > "$tmp/mock/ldd" <<'MOCK'
#!/usr/bin/env bash
set -euo pipefail
[[ "$#" == 1 && -f "$1" && -x "$1" ]] || exit 1
[[ "$(head -n 1 "$1")" == '#!/bin/sh' ]] || exit 1
printf 'fixture: dependency resolution succeeded\n'
MOCK
chmod +x "$tmp/mock/curl" "$tmp/mock/uname" "$tmp/mock/ldd"
export PATH="$tmp/mock:$PATH"
unset DIYPETS_LOCAL_ARCHIVE DIYPETS_LOCAL_CHECKSUM
export DIYPETS_VERSION=v0.4.1
for target in x86_64-unknown-linux-gnu aarch64-apple-darwin; do
  case "$target" in
    x86_64-*) export MOCK_OS=Linux MOCK_ARCH=x86_64 ;;
    *) export MOCK_OS=Darwin MOCK_ARCH=arm64 ;;
  esac
  stage="$tmp/diypets-$target"
  mkdir -p "$stage/assets/dog" "$stage/catalog_icons"
  for bin in diypets diypets-settings diypets-creator; do
    printf '#!/bin/sh\necho fixture\n' > "$stage/$bin"
    chmod +x "$stage/$bin"
  done
  echo fixture > "$stage/assets/dog/deskpet.xml"
  echo fixture > "$stage/catalog_icons/dog.png"
  echo '{}' > "$stage/catalog.json"
  archive="$FIXTURES/diypets-$target.tar.gz"
  tar -czf "$archive" -C "$tmp" "diypets-$target"
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$archive" > "$archive.sha256"
  else
    shasum -a 256 "$archive" > "$archive.sha256"
  fi
  export DIYPETS_INSTALL_DIR="$tmp/install $target"
  output="$(bash "$root/install.sh")"
  printf '%s\n' "$output"
  grep -Fxq "SHA-256 verification passed" <<< "$output"
  for bin in diypets diypets-settings diypets-creator; do
    test "$("$DIYPETS_INSTALL_DIR/$bin")" = fixture
  done
  test -f "$DIYPETS_INSTALL_DIR/assets/dog/deskpet.xml"
  test -f "$DIYPETS_INSTALL_DIR/catalog_icons/dog.png"
  test -f "$DIYPETS_INSTALL_DIR/catalog.json"
  printf '%064d  invalid\n' 0 > "$archive.sha256"
  export DIYPETS_INSTALL_DIR="$tmp/reject-$target"
  if bash "$root/install.sh"; then
    echo "Invalid checksum was accepted" >&2
    exit 1
  fi
  test ! -e "$DIYPETS_INSTALL_DIR"
done
export MOCK_OS=Darwin MOCK_ARCH=x86_64
export DIYPETS_INSTALL_DIR="$tmp/unsupported"
if bash "$root/install.sh"; then
  echo "Unsupported architecture was accepted" >&2
  exit 1
fi
test ! -e "$DIYPETS_INSTALL_DIR"
echo "Unix installer fixture checks passed"
