# WinGet automatic updates

DIYPets is registered as `smresponsibilities.diypets` (initial submission [#487350](https://github.com/microsoft/winget-pkgs/pull/487350)).

The workflow runs after a stable GitHub Release is published and at minute 23 of every hour. The scheduled fallback handles publication by a workflow token, missed events, and initial setup. It reconciles the latest stable published release, not every historical release. Manual runs default to dry-run; select Submit to create the upstream PR. Microsoft still reviews/merges each PR; no workflow bypasses moderator approval.

## One-time setup

Create an expiring classic GitHub PAT with only `public_repo` scope under the account that owns the existing WinGet fork and has signed the CLA. Store it as the Actions repository secret `WINGET_CREATE_GITHUB_TOKEN`. Never paste it into a chat, commit, CLI argument, or issue. Rotate before expiry. The PAT is available only to the final submission step; the preflight job does not receive it. It is sent only as an HTTPS authorization header to api.github.com, never passed on the command line. The deterministic fork branch automation/diypets-<version> is created from current upstream master; it is never force-pushed. If a previous run created the branch but not the PR, recovery requires the exact expected diff and file bytes. Protect main and review workflow changes.

Merge this workflow into main, then manually run WinGet automatic package updates with submit unchecked. Review the generated artifact. Run again with submit checked, or let the scheduled reconciliation submit automatically. No secret is required for dry run.

The preflight reads the current accepted upstream manifests and preserves their package metadata, portable aliases and VC++ dependency. It refuses older/already submitted versions, any open DIYPets PR, draft/prerelease/incomplete releases, checksum mismatch, unknown PE imports, invalid schema, and failed packaged headless smoke tests. The final step rechecks duplicate submissions. A closed unmerged same-version submission requires manual review; no automatic resubmission. The pipeline never removes earlier versions.

The current tests use a developer runner; they do not certify clean Windows machines. New runtime dependencies or installer layouts need a deliberate manifest update. If a future release is missing assets or fails validation, inspect the run and repair the release process; never silently overwrite published assets.

The exact Microsoft frozen 1.28.0 JSON schemas are validated independently. The native WinGet client may report only the three known schema-header warnings caused by embedded schema differences; all other warnings or errors block submission. The manifest bundle SHA-256 is transferred as a job output and checked again on a separate runner. The final step requires GitHub's published asset digest to still match the manifest before creating a PR.

Official tools: https://github.com/microsoft/winget-create and https://learn.microsoft.com/en-us/windows/package-manager/package/repository.

PR validation runs two independent Windows dry runs against v0.4.3 and compares exact manifest bytes, dependency report and bundle hashes. The PR-only historical fixture explicitly uses v0.4.2 as the accepted template and v0.4.3 as the target, even after v0.4.3 is listed. This mode is restricted to pull_request events; production duplicate detection is never bypassed. Live publication always discovers the target dynamically. Native validation allows only the exact observed warnings on WinGet v1.11.510, after the canonical header and official schema checks; it does not blanket-ignore warnings.

The native v1.11.510 client treats the schema header type as case-sensitive: preserve `defaultLocale` (as in the accepted upstream manifest), even though the frozen schema $id uses lowercase `defaultlocale`. The independent schema check normalizes only that spelling and the native warning policy recognizes only the three observed headers.

The native warning classifier accepts only Microsoft's documented warning HRESULT 0x8A150028 (signed -1978335192), never generic exit 1 or actual validation failure 0x8A150029. The exact output from CI #6 is checked in as a regression fixture.


### Hosted graphical test correction

Run 47929930132 failed on the installed GUI because the hosted Windows OpenGL implementation was below 2.0. The installed-desktop job now uses the same SHA-256-pinned CI-only Mesa software driver as the successful native release acceptance. It refuses DLL collisions, records injected DLL and executable hashes, removes only injected files, and checks the executable hashes before uninstall. The public package and manifests are unchanged. This is hosted software-rendered evidence, not physical-GPU certification. Fresh CI is required before merge.

Run 49320276910 independently passed both manifest dry runs and their comparison. The native installation job reached temporary Mesa injection, but Windows PowerShell rejected piped string inputs to Get-FileHash (InputObjectNotBound), before capture. The correction uses explicit -LiteralPath for every installed executable and injected DLL, and a ten-iteration Windows PowerShell regression covering spaces, wildcard-like brackets and JSON record counts. Native capture is still required; the portable container does not provide PowerShell.

Run 49359247538 failed before installation: Windows PowerShell 5.1 returned a nested array from ConvertFrom-Json, making the regression's pipeline count assertion incorrect. The new portable Python transaction replaces the PowerShell hash/JSON/copy/cleanup path entirely. Six filesystem regression cases were executed ten times locally (60 passing cases); CI repeats the same tests on Windows before invoking the real capture. The native child process remains mandatory and failure propagates; collision protection, copied-driver byte checks, cleanup and executable before/after hashes remain fail-closed. Native Windows execution is not locally available.
