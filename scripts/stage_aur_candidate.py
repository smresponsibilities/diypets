#!/usr/bin/env python3
"""Stage an AUR candidate from the same accepted archive; never upload to AUR."""
import argparse
from pathlib import Path
from build_stable_deb import ARCHIVE,verify_archive,version_from_manifest

def stage(archive,manifest,out):
    digest=verify_archive(archive)
    version=version_from_manifest(manifest)
    out.mkdir(parents=True,exist_ok=False)
    body="""# SPDX-License-Identifier: 0BSD
# Maintainer: Shivam Mahajan <https://github.com/smresponsibilities>
pkgname=diypets-bin
pkgver=@VERSION@
pkgrel=1
pkgdesc='Cross-platform desktop mascot engine, sprite editor and MCP server'
arch=('x86_64')
url='https://shivammahajan.com/diypets/'
license=('MIT' 'Apache-2.0')
depends=('gtk3' 'libayatana-appindicator' 'xdotool' 'libxcb' 'libxkbcommon' 'libxkbcommon-x11' 'mesa' 'libglvnd')
provides=('diypets')
conflicts=('diypets')
options=('!strip' '!debug')
source=('https://github.com/smresponsibilities/diypets/releases/download/v@VERSION@/@ARCHIVE@')
sha256sums=('@DIGEST@')

package() {
  cd "$srcdir/diypets-x86_64-unknown-linux-gnu"
  local root="$pkgdir/usr/lib/diypets"
  for n in diypets diypets-settings diypets-creator; do
    install -Dm755 "$n" "$root/$n"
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
    (out/"PKGBUILD").write_text(body.replace("@VERSION@",version).replace("@ARCHIVE@",ARCHIVE).replace("@DIGEST@",digest))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive",type=Path,required=True)
    p.add_argument("--manifest",type=Path,default=Path("Cargo.toml"))
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    stage(a.archive,a.manifest,a.out)
