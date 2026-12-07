# WinGet automatic updates

DIYPets is registered as `smresponsibilities.diypets` (initial submission [#487350](https://github.com/microsoft/winget-pkgs/pull/487350)).

The workflow runs after a stable GitHub Release is published and at minute 23 of every hour. The scheduled fallback handles publication by a workflow token, missed events, and initial setup. It reconciles the latest stable published release, not every historical release. Manual runs default to dry-run; select Submit to create the upstream PR. Microsoft still reviews/merges each PR; no workflow bypasses moderator approval.

## One-time setup

Create an expiring classic GitHub PAT with only `public_repo` scope under the account that owns the existing WinGet fork and has signed the CLA. Store it as the Actions repository secret `WINGET_CREATE_GITHUB_TOKEN`. Never paste it into a chat, commit, CLI argument, or issue. Rotate before expiry. The PAT is available only to the final submission step; the preflight job does not receive it. Protect main and review workflow changes.

Merge this workflow into main, then manually run WinGet automatic package updates with submit unchecked. Review the generated artifact. Run again with submit checked, or let the scheduled reconciliation submit automatically. No secret is required for dry run.

The preflight reads the current accepted upstream manifests and preserves their package metadata, portable aliases and VC++ dependency. It refuses older/already submitted versions, any open DIYPets PR, draft/prerelease/incomplete releases, checksum mismatch, unknown PE imports, invalid schema, and failed packaged headless smoke tests. The final step rechecks duplicate submissions. A closed unmerged same-version submission requires manual review; no automatic resubmission. The pipeline never removes earlier versions.

The current tests use a developer runner; they do not certify clean Windows machines. New runtime dependencies or installer layouts need a deliberate manifest update. If a future release is missing assets or fails validation, inspect the run and repair the release process; never silently overwrite published assets.

Official tools: https://github.com/microsoft/winget-create and https://learn.microsoft.com/en-us/windows/package-manager/package/repository.
