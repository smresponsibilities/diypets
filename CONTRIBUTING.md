# Contributing to DIYPets

Thanks for helping make DIYPets faster, cuter, and easier to customize!

## Local Setup

1. Install stable Rust (`rustup toolchain install stable`) and Python 3 + Pillow (`pip install pillow`) if editing sprite sheets.
2. On Windows, if `C:` disk space is tight during Cargo builds, route build artifacts to a secondary drive:
   ```powershell
   $env:CARGO_TARGET_DIR = "D:\cargo-tmp\target"
   ```
3. Verify tests pass locally:
   ```bash
   cargo test --all-targets
   ```

## PR Validation Checklist

1. **Unit & Regression Tests:** `cargo test --all-targets` passes with `0` failures.
2. **Lint & Formatting:** `cargo clippy --all-targets -- -D warnings` passes cleanly.
3. **Sprite & GIF Visual Validation:** If your PR touches `assets/` or `docs/sprites/`, run:
   ```bash
   python scripts/validate_sprites.py
   ```
   Open `target/visual-audit/contact_sheet.png` and `target/visual-audit/*_walk.gif` to confirm transparent corners, locked foot baselines, and crisp eyes.

## Where to Start

- **Good First Issues:** Tooltips, new unit tests, eSheep pack metadata, docs improvements.
- **Medium Features:** Studio 8-bit brush tools, GIF exporter, Scratch-style Costumes flipbook, Coding-Agent hook presets.
- Browse [`TICKETS.md`](TICKETS.md) and open an issue using our templates before starting large features.

## First contribution

Start with the [open issues](https://github.com/smresponsibilities/diypets/issues) and [TICKETS.md](TICKETS.md). Documentation corrections, reproducible bug reports, focused Rust tests, and sprite metadata are useful even if you have never contributed to a Rust project before. Check whether someone is already working on the same task.

Fork the repository, create a branch from `main`, and keep your pull request focused on one change. Include the reason for the change, reproduction steps where applicable, and commands actually run. For desktop behavior, state the OS, version and display environment; a build or headless MCP handshake is not proof of native behavior.

For new mascots or sprite assets, include the source, creator and license, and confirm that redistribution is permitted. Do not submit unlicensed character art. For MCP changes, distinguish protocol initialization/tool discovery from actions requiring the running desktop app.

Read [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) and [SECURITY.md](SECURITY.md). Report security problems through the documented security route, not a public exploit report.

## Contribution quality

Review every changed line and remove unrelated generated output. If you use an AI tool, disclose material assistance in the PR and verify the result yourself. Do not submit speculative fixes, fabricated test output, bulk cosmetic rewrites or assets with uncertain provenance. Say which checks you could not run. Maintainer review is required before merging.
