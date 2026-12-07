#!/usr/bin/env bash
set -euo pipefail
repo="smresponsibilities/diypets"
version="${DIYPETS_VERSION:-latest}"
dir="${DIYPETS_INSTALL_DIR:-$HOME/.local/share/diypets-app}"
case "$(uname -s):$(uname -m)" in
  Linux:x86_64|Linux:amd64) target=x86_64-unknown-linux-gnu ;;
  Darwin:arm64|Darwin:aarch64) target=aarch64-apple-darwin ;;
  *) echo "Unsupported prebuilt OS/architecture; build with cargo install diypets." >&2; exit 1 ;;
esac
if [[ "$version" == latest ]]; then
  base="https://github.com/$repo/releases/latest/download"
elif [[ "$version" =~ ^v?[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
  base="https://github.com/$repo/releases/download/v${version#v}"
else
  echo "Use latest or a stable version such as v0.4.1." >&2; exit 1
fi
archive="diypets-$target.tar.gz"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
# Allow CI/offline installs of the exact release archive, with its checksum.
local_archive="${DIYPETS_LOCAL_ARCHIVE:-}"
local_checksum="${DIYPETS_LOCAL_CHECKSUM:-}"
if [[ -n "$local_archive" || -n "$local_checksum" ]]; then
  if [[ ! -f "$local_archive" || ! -f "$local_checksum" ]]; then
    echo "Both DIYPETS_LOCAL_ARCHIVE and DIYPETS_LOCAL_CHECKSUM must be files." >&2; exit 1
  fi
  cp -- "$local_archive" "$tmp/$archive"
  cp -- "$local_checksum" "$tmp/$archive.sha256"
else
  curl -fsSL "$base/$archive" -o "$tmp/$archive"
  curl -fsSL "$base/$archive.sha256" -o "$tmp/$archive.sha256"
fi
expected="$(awk 'NR==1 {print tolower($1)}' "$tmp/$archive.sha256")"
if command -v sha256sum >/dev/null 2>&1; then
  actual="$(sha256sum "$tmp/$archive" | awk '{print $1}')"
elif command -v shasum >/dev/null 2>&1; then
  actual="$(shasum -a 256 "$tmp/$archive" | awk '{print $1}')"
else
  echo "SHA-256 utility required; refusing unverified install." >&2; exit 1
fi
if [[ ! "$expected" =~ ^[0-9a-f]{64}$ || "$actual" != "$expected" ]]; then
  echo "SHA-256 verification failed; no files installed." >&2; exit 1
fi
echo "SHA-256 verification passed"
mkdir "$tmp/extract"
tar -xzf "$tmp/$archive" -C "$tmp/extract"
stage="$tmp/extract/diypets-$target"
for bin in diypets diypets-settings diypets-creator; do
  [[ -f "$stage/$bin" && -x "$stage/$bin" ]] || { echo "Missing executable: $bin" >&2; exit 1; }
done
[[ -d "$stage/assets" && -d "$stage/catalog_icons" && -f "$stage/catalog.json" ]] || { echo "Missing bundled release assets." >&2; exit 1; }
if [[ "$target" == x86_64-unknown-linux-gnu ]]; then
  command -v ldd >/dev/null 2>&1 || { echo "ldd is required to verify Linux runtime libraries." >&2; exit 1; }
  incompatible=0
  for bin in diypets diypets-settings diypets-creator; do
    if ! libraries="$(LC_ALL=C ldd "$stage/$bin" 2>&1)" || grep -q 'not found' <<< "$libraries"; then
      printf 'Incompatible runtime for %s:\n%s\n' "$bin" "$libraries" >&2
      incompatible=1
    fi
  done
  if (( incompatible )); then
    echo "Install missing system libraries or use a compatible distribution; no files installed." >&2
    echo "Ubuntu 24.04: sudo apt-get install libgtk-3-0t64 libayatana-appindicator3-1 libxdo3 libgl1 libegl1 libxkbcommon-x11-0 libxcb-shape0 libxcb-xfixes0 libxcb-render0" >&2
    exit 1
  fi
fi
mkdir -p "$dir"
cp -R "$stage/." "$dir/"
echo "Installed DIYPets to $dir"
# Keep binaries and assets together. Do not silently modify shell startup files.
case ":$PATH:" in
  *":$dir:"*) ;;
  *) printf 'To add DIYPets to PATH, run and optionally add to your shell profile:\nexport PATH=%q:"$PATH"\n' "$dir" ;;
esac
printf 'Verify: %q --version\n' "$dir/diypets"
