#!/usr/bin/env python3
"""Stage a pinned Arch-native source package; never upload to AUR."""
import argparse
import re
from pathlib import Path
from build_stable_deb import version_from_manifest

def stage(commit,manifest,out):
    if not re.fullmatch(r"[0-9a-f]{40}",commit):
        raise ValueError("Expected full immutable Git commit")
    version=version_from_manifest(manifest)
    out.mkdir(parents=True,exist_ok=False)
    body="""# Maintainer: Shivam Mahajan <https://github.com/smresponsibilities>
pkgname=diypets
pkgver=@VERSION@
pkgrel=1
pkgdesc='Cross-platform desktop mascot engine, sprite editor and MCP server'
arch=('x86_64')
url='https://shivammahajan.com/diypets/'
license=('MIT' 'Apache-2.0')
depends=('gtk3' 'libayatana-appindicator' 'xdotool' 'libxcb' 'libxkbcommon' 'libxkbcommon-x11' 'mesa' 'libglvnd')
makedepends=('git' 'rust' 'pkgconf')
conflicts=('diypets-bin')
# GCC LTO objects from ring cannot be linked by Rust's LLVM linker.
options=('!strip' '!debug' '!lto')
_commit=@COMMIT@
source=("diypets-source::git+https://github.com/smresponsibilities/diypets.git#commit=$_commit")
sha256sums=('SKIP')

prepare() {
  cd "$srcdir/diypets-source"
  test "$(git rev-parse HEAD)" = "$_commit"
  cargo fetch --locked --target x86_64-unknown-linux-gnu
}

build() {
  cd "$srcdir/diypets-source"
  export CARGO_TARGET_DIR="$PWD/target"
  cargo build --frozen --release
}

package() {
  cd "$srcdir/diypets-source"
  local root="$pkgdir/usr/lib/diypets"
  for n in diypets diypets-settings diypets-creator; do
    install -Dm755 "target/release/$n" "$root/$n"
    install -d "$pkgdir/usr/bin"
    ln -s "../lib/diypets/$n" "$pkgdir/usr/bin/$n"
  done
  cp -r assets catalog_icons "$root/"
  install -Dm644 catalog.json "$root/catalog.json"
  install -Dm644 CREDITS.md "$root/CREDITS.md"
  touch "$root/.diypets-managed"
  install -Dm644 LICENSE-MIT "$pkgdir/usr/share/licenses/$pkgname/LICENSE-MIT"
  install -Dm644 LICENSE-APACHE "$pkgdir/usr/share/licenses/$pkgname/LICENSE-APACHE"
}
"""
    (out/"PKGBUILD").write_text(body.replace("@VERSION@",version).replace("@COMMIT@",commit))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--commit",required=True)
    p.add_argument("--manifest",type=Path,default=Path("Cargo.toml"))
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    stage(a.commit,a.manifest,a.out)
