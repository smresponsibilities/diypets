# DIYPets distribution tracker

Snapshot: 2026-12-14 IST. Read CONTRIBUTING.md and refresh actual PR/CI state. This tracker is an incremental agent backlog, not an exhaustive external submission inventory. Search existing issues, PRs and catalog entries before acting.

## Platform expansion backlog

Recorded 2026-12-08 IST. This is an ordered work queue, not a list of accepted packages. Recheck live PRs, upstream eligibility and release availability before acting. Do not widen release scope or delay already-ready releases merely to finish all rows.

### Existing work — resume first

- [#81](https://github.com/smresponsibilities/diypets/pull/81) cross-platform renderer is merged; exact candidate `0860c057` passed [native CI 48569633701](https://github.com/smresponsibilities/diypets/actions/runs/48569633701) on all three platforms. Hosted VM evidence does not establish physical hardware or package-manager installation.
- [#77](https://github.com/smresponsibilities/diypets/pull/77) Windows runtime/archive gate: old CI passed, but the branch predates #81 and conflicts with main. Reconcile its audit, packaging and distribution changes without replacing the accepted renderer or dropping the stronger native gate. No merge until the reconciled revision passes.
- [#78](https://github.com/smresponsibilities/diypets/pull/78) WinGet auto-update: [47929930132](https://github.com/smresponsibilities/diypets/actions/runs/47929930132) passed independent manifest dry runs but failed installed GUI OpenGL. Updated candidate `58114cbc` retains main, provisions the same SHA-pinned CI-only software OpenGL as native acceptance, and checks that executable bytes are unchanged. Fresh hosted CI remains required. [Scoop PR #1](https://github.com/smresponsibilities/diypets-bucket/pull/1) and [Homebrew PR #1](https://github.com/smresponsibilities/homebrew-tap/pull/1) still require current-state review.
- [#79](https://github.com/smresponsibilities/diypets/pull/79) Ubuntu 24.04 amd64 DEB: [48089430588](https://github.com/smresponsibilities/diypets/actions/runs/48089430588) passed on its old stacked branch. Refresh on the reconciled #77 parent and retest exact artifact provenance, install, native rendering and purge before integrating.
- WinGet listing already accepted historically ([upstream PR](https://github.com/microsoft/winget-pkgs/pull/487350)); refresh current public availability. Cargo-binstall metadata exists; validate actual install before claiming support.

### Ordered additional channels

| Batch | Target | Acceptance and implementation gate |
|---|---|---|
| 1 | Ubuntu/Debian .deb | Finish existing draft. Ubuntu 24.04 amd64 clean-container apt install of declared dependencies, native desktop screenshot, purge, version and ABI checks. Debian releases require separately verified compatibility; do not claim Ubuntu 22.04 or Debian support from GLIBC 2.39. |
| 2 | [Chocolatey](https://docs.chocolatey.org/en-us/create/create-packages/) | Free community package eligibility; exact public Windows archive and checksums, noninteractive install/uninstall/upgrade, native screenshot; verify moderation and dependencies. Assess [Chocolatey AU](https://github.com/chocolatey-community/chocolatey-au) only after initial acceptance. |
| 3 | [AUR binary package](https://wiki.archlinux.org/title/AUR_submission_guidelines) | Check package name/ownership and existing drafts; PKGBUILD + .SRCINFO, checksums, non-root makepkg, namcap, clean Arch installation and GUI test; verify upstream submission/account rules. |
| 4 | [Pacstall](https://github.com/pacstall/pacstall) and [AM/AppMan](https://am.osowoso.org/) | Verify official intake, supported archive type, metadata and update conventions; no package if incompatible. Actual install/uninstall in supported Linux environment; avoid duplicated or misrepresented listings. |
| 5 | [Open Build Service](https://build.opensuse.org/) | Investigate free project eligibility and supported target distributions, repository hosting and account requirements; build independent Ubuntu/Debian, Fedora and openSUSE packages with native acceptance per target. Never assume hosted packages or permission. |
| 6 | [AppImage](https://docs.appimage.org/) and Fedora/openSUSE RPM | Portable artifact plus genuine native package; test dependencies, ABI baseline, desktop entry/icon, FUSE/extraction fallback for AppImage; RPM install/upgrade/removal and rpmlint on target distro. No unsupported cross-distro claims. |
| 7 | Additional CPU architectures | Test actual arm64 Linux, x86-64/arm64 macOS and Windows architectures as appropriate. Build, inspect architecture, install and run on real target or explicitly qualified emulation. |
| 8 | [Flathub](https://docs.flathub.org/docs/for-app-authors/submission/) and [Snap](https://snapcraft.io/docs) | Assess sandbox and desktop integration first. No broad permission escalation or classic confinement bypass. Require genuine user benefit and compliance, actual native launch and uninstall. Hold Clickless if global input/uinput cannot be supported safely. |
| Parallel low-cost | [cargo-binstall](https://github.com/cargo-bins/cargo-binstall), [Nixpkgs](https://github.com/NixOS/nixpkgs) | Verify binstall metadata and exact compatible binary distribution before claim; Nix uses actual package closure, runtime dependencies and launch test, not just build. Resume existing work rather than duplicate. |

### User acquisition alongside packaging

DIYPets: desktop customization and Linux ricing communities, virtual pet directories, pixel-art communities and MCP ecosystems. Verify existing external PRs and accepted listings first; no duplication. Both: AlternativeTo-style independent software directories, native package search pages, and truthful platform-specific download/SEO pages after actual availability. Only approved submission routes; no automated community posts, fake reviews, votes, competitor-thread promotion or unsolicited contact. Track accepted listings, actual release downloads, crate downloads and CI-generated/repeated downloads separately; none is a unique-user count.

### Explicitly deferred

Signing/notarization, SBOM, attestations, Dependabot grouping and shared distribution workflow consolidation are later improvements, not the immediate platform-expansion goal. Mandatory upstream signing or safety requirements remain release gates; do not bypass them. Do not create additional infrastructure-only PRs ahead of the current channel backlog without a concrete blocker or owner approval.
