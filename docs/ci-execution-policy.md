# CI execution policy

## Default: inexpensive checks on routine work

Regular CI stays automatic on main and PRs: locked Cargo tests, Clippy, security advisory checks, installer checks, and headless MCP smoke. Do not remove these checks to save desktop-runner time.

## Full native acceptance: explicit, one-shot, release-gated

| Trigger | Expensive three-platform UI matrix |
|---|---|
| Ordinary PR open/update/reopen or push to main | No |
| Add the `full-native-ui` label to a PR | Yes, exact PR head at labeling |
| Another commit while the label remains | No |
| Remove and re-add that label after changes | Yes, new exact head |
| Other PR labels | No native jobs (skipped workflow) |
| Actions → Run workflow, empty draft_tag | Yes, selected revision; read-only |
| Actions → Run workflow, main and matching draft_tag | Yes, after exact main CI succeeds; creates draft only |
| Push a release tag `v*` | Yes, mandatory before draft assets |

Choose full acceptance for changes to rendering, platform adapters, window positioning, DPI, Settings, Creator, installer/package contents, input handling, UI harnesses, or core runtime behavior. Run once after the major batch is stable rather than on every intermediate commit. Do not reuse an earlier SHA's successful report for a changed candidate. A tag always builds and tests again; no stale artifact can satisfy release publication.

The release workflow remains read-only for PRs and manual acceptance-only runs. The tag-triggered and explicit browser-draft routes request write permission only after every matrix job succeeds. Neither automatically publishes a public release.

## Browser-only release (no local build or tag commands)

1. Prepare the version in Cargo.toml, Cargo.lock and CHANGELOG.md on main. Wait for standard main CI to pass.
2. Open [Release and native graphical acceptance](https://github.com/smresponsibilities/diypets/actions/workflows/release.yml), choose Run workflow on main, and enter the exact stable tag (for example `v0.4.4`). Leaving it empty performs read-only acceptance.
3. The workflow checks current main, matching version and changelog, latest successful exact-SHA CI and all ten required jobs in the same attempt. It builds and tests the unchanged three-platform matrix, verifies the exact archives and checks main and CI again. It creates a lightweight tag at the tested SHA (or safely reuses the identical tag if no release exists), then uploads seven assets to a draft with changelog notes.
4. Inspect the [draft release](https://github.com/smresponsibilities/diypets/releases) and publish it from GitHub when satisfied. Publication remains the owner approval. Existing releases, including drafts, are not overwritten. If a draft upload fails partway, inspect the incomplete draft and exact tag before any cleanup/retry; the workflow refuses to overwrite it. An existing identical lightweight tag without a release can be reused. Do not delete published tags or releases.

The GitHub Actions token creates the tag within this run, so a second tag-triggered build is not required. No extra secret is needed for this GitHub release path. Separate crates.io publication and external package-catalog updates are not performed by this workflow.

To rerun after subsequent changes, use the Actions page, or remove and re-add the label. From an authenticated maintainer CLI:

```bash
gh pr edit <PR> --remove-label full-native-ui
gh pr edit <PR> --add-label full-native-ui
# Alternatively (workflow must exist on default branch):
gh workflow run release.yml --ref <branch>
```

A skipped native workflow is intentionally not native certification. Check the exact candidate SHA and full UI reports before release. This opt-in policy does not override branch-protection requirements or the tag release gate.

## Environment and evidence

Windows hosted runners can lack OpenGL 2.0. Provision a SHA-256-pinned Mesa software driver only beside the extracted test executables, never inside shipped archives. Report this as software-rendered hosted UI, not evidence of physical GPU compatibility. Linux uses isolated authenticated X11 displays and real compositor/output transitions. macOS uses observed native transitions and synthetic gesture injection. Physical trackpad/GPU/DPI/hotplug and desktop-environment differences need dedicated CI hardware/VMs when available, not per-release human clicking.

Do not claim exhaustive coverage of unknown edge cases; keep [the UI inventory](native-ui-coverage.md) current and require explicit evidence for every implemented checkpoint.
