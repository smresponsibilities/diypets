# Release and distribution automation

Release tags must point to main and match Cargo.toml. The Release workflow builds all three OS archives, verifies dependencies and rendered Windows desktop windows, performs a crates.io dry run, and creates a draft only after assembly passes. The maintainer publishes the reviewed draft; published assets must not be replaced.

## crates.io

`crates-publish.yml` discovers a published stable release, requires the complete release asset metadata including SHA256SUMS.txt, checks the live sparse registry for duplicates, and refuses a yanked version or rollback. It verifies the tag is an ancestor of main, then dry-runs the exact source. PRs run discovery unit tests only. Manual runs default to dry-run. Scheduled reconciliation also handles GitHub events that are not triggered when another workflow uses GITHUB_TOKEN.

One-time activation:
1. At https://crates.io/crates/diypets/settings configure a GitHub trusted publisher: owner smresponsibilities, repository diypets, workflow crates-publish.yml, environment crates-io.
2. Create the GitHub environment crates-io and configure appropriate deployment restrictions and reviewer approval.
3. Set repository Actions variable CRATES_AUTO_PUBLISH=true only after verifying the trusted publisher configuration. Without the variable, the credentialed job is skipped.

No long-lived crates.io token is needed. Only the publish job receives OIDC permissions; the registry token is acquired after the repeated dry run. Registry writes are not attempted from PRs. Review failures and retry the workflow; existing versions are successful no-ops except yanked versions.

WinGet uses its separate guarded workflow (PR #78), and the Homebrew tap repository owns macOS/Linux Homebrew, AUR and Nix candidate builds. Each channel advances only after its own gates pass.
