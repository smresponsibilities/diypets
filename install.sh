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
curl -fsSL "$base/$archive" -o "$tmp/$archive"
curl -fsSL "$base/$archive.sha256" -o "$tmp/$archive.sha256"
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
mkdir -p "$dir"
cp -R "$stage/." "$dir/"
echo "Installed DIYPets to $dir"
# Keep binaries and assets together. Do not silently modify shell startup files.
case ":$PATH:" in
  *":$dir:"*) ;;
  *) printf 'To add DIYPets to PATH, run and optionally add to your shell profile:\nexport PATH=%q:"$PATH"\n' "$dir" ;;
esac
printf 'Verify: %q --version\n' "$dir/diypets"
