# Security Policy

If you discover a security vulnerability (such as path traversal in pack loading or unsafe XML parsing), please report it privately via GitHub Security Advisories on `smresponsibilities/diypets` rather than opening a public issue.

## Dependency advisory triage (2026-11-29)

The audit on PR #12 reported zero vulnerabilities and five warnings. Targeted lockfile candidates for rustix 1.1.6 (RUSTSEC-2026-0486) and tokio 1.53.3 (RUSTSEC-2026-0386) must pass Cargo's locked resolution and all CI jobs before release. The unaffected rustix 0.38 line remains unchanged.

| Advisory | Dependency | Disposition |
| --- | --- | --- |
| RUSTSEC-2024-0429 | glib 0.18.5 | Unsound VariantStrIter implementations; fixed in 0.20+. Current Linux tray-icon/libappindicator/GTK3 stack uses the 0.18 family. Migration requires an upstream-compatible dependency update; reachability not established. |
| RUSTSEC-2024-0370 | proc-macro-error 1.0.4 | Unmaintained, pulled in through glib-macros/gtk3-macros. Revisit alongside tray dependency migration. |
| RUSTSEC-2026-0192 | ttf-parser 0.25.1 | Unmaintained font parser via owned_ttf_parser/ab_glyph. No patched release identified; revisit upstream font stack. |

Warnings remain visible; no advisory is suppressed or declared unreachable. Recheck before each release.
