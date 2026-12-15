# Next stable Linux packages

The native Linux release job now builds an Ubuntu 24.04 amd64 DEB from the exact accepted tarball and checks each executable against the local release build. It enforces the existing glibc 2.39 ceiling, calculates ELF dependencies, installs/purges in a clean Ubuntu container, and captures the installed desktop binaries in a private X11 session.

Only successful jobs retain the exact DEB and named SHA-256 sidecar alongside the seven historical release assets. Draft creation is dispatch-only on main; the release gate now requires all nine exact assets and their digests. Existing releases are never modified by this candidate.

The same Linux job stages an AUR PKGBUILD from the verified archive hash. A real Arch Linux container generates .SRCINFO as an unprivileged builder, checks the source, builds, installs, compares executable bytes, verifies builtins and uninstalls. The staged PKGBUILD/.SRCINFO is evidence, not an AUR publication. Before submission, ensure the **published** release has that exact version and digest, review the AUR submission rules, and use authorized maintainer credentials.

Nix is a pinned first-party flake, not an entry in nixpkgs. The Nix CI builds the x86_64-linux output and validates its version and builtins. Nixpkgs submission and other Nix platforms are not certified.

Managed-package resource markers keep user preferences, thumbnail caches and exported pets in user-owned directories, not immutable package trees. Portable archive behavior remains unchanged.

The currently published v0.4.4 remains unchanged; release candidates must receive a new stable version and pass all applicable CI before a release dispatch. No APT repository is created by a standalone DEB.
