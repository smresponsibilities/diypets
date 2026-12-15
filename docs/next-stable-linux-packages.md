# Next stable Linux packages

The native Linux release job now builds an Ubuntu 24.04 amd64 DEB from the exact accepted tarball and checks each executable against the local release build. It enforces the existing glibc 2.39 ceiling, calculates ELF dependencies, installs/purges in a clean Ubuntu container, and captures the installed desktop binaries in a private X11 session.

Only successful jobs retain the exact DEB and named SHA-256 sidecar alongside the seven historical release assets. Draft creation is dispatch-only on main; the release gate now requires all nine exact assets and their digests. Existing releases are never modified by this candidate.

The same Linux job stages an AUR source PKGBUILD pinned to the exact Git commit. Arch ships libxdo.so.4, whereas the Ubuntu binary links libxdo.so.3; reusing that binary is invalid. A real Arch Linux container generates .SRCINFO as an unprivileged builder, fetches locked dependencies, builds offline with Cargo --frozen, installs, compares executable bytes, checks runtime libraries and builtins, and uninstalls. The staged package is named diypets (source), not diypets-bin. The old unpublished binary template is not a supported distribution route. Before AUR submission, regenerate from the approved stable release commit and review the package with authorized maintainer credentials.

Nix is a pinned first-party flake, not an entry in nixpkgs. The Nix CI builds the x86_64-linux output and validates its version and builtins. Nixpkgs submission and other Nix platforms are not certified.

Managed-package resource markers keep user preferences, thumbnail caches and exported pets in user-owned directories, not immutable package trees. Portable archive behavior remains unchanged.

The currently published v0.4.4 remains unchanged; release candidates must receive a new stable version and pass all applicable CI before a release dispatch. No APT repository is created by a standalone DEB.

Arch's Rust packaging guidelines require disabling makepkg LTO for cross-language crates such as ring when using GCC. The source candidate disables that packaging option, preserving Cargo's locked dependencies and all runtime verification. See https://wiki.archlinux.org/title/Rust_package_guidelines.
