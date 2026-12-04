# Security Policy

If you discover a security vulnerability (such as path traversal in pack loading or unsafe XML parsing), please report it privately via GitHub Security Advisories on `smresponsibilities/diypets` rather than opening a public issue.

## Dependency advisory review (2026-11-29)

The RustSec review of the 0.4.1 lockfile reported zero vulnerability-class advisories and five informational advisories. The two patchable versions are updated in the pre-release lockfile: rustix 1.1.5 -> 1.1.6 (RUSTSEC-2026-0486), tokio 1.53.1 -> 1.53.3 (RUSTSEC-2026-0386). Recheck CI for the actual current status.

Remaining transitive advisories (not ignored or suppressed):

| Advisory | Dependency path in lockfile | Rationale |
| --- | --- | --- |
| RUSTSEC-2024-0429 | diypets -> tray-icon 0.19.3 -> libappindicator 0.9.0 -> glib 0.18.5 | VariantStrIter unsoundness fixed in glib >=0.20.0, outside the existing GTK stack's compatible range. No direct use of VariantStrIter is known; transitive reachability is not established. Review coordinated tray/GTK upgrades rather than forcing a breaking override. |
| RUSTSEC-2024-0370 | diypets -> tray-icon 0.19.3 -> libappindicator 0.9.0 -> glib 0.18.5 -> glib-macros 0.18.5 -> proc-macro-error 1.0.4 | Unmaintained compile-time macro dependency; requires upstream macro migration. Also used by gtk3-macros. |
| RUSTSEC-2026-0192 | diypets -> winit 0.30.13 -> sctk-adwaita 0.10.1 -> ab_glyph 0.2.32 -> owned_ttf_parser 0.25.1 -> ttf-parser 0.25.1 | Unmaintained font parser; replacement requires upstream font stack migration. Not a claim that all font parsing is safe. |

Revisit when compatible upstream updates become available. Keep RustSec informational warnings visible; do not add blanket ignores.
