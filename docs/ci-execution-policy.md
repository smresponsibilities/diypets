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
| Actions → Run workflow, selected branch | Yes, selected revision |
| Push a release tag `v*` | Yes, mandatory before draft assets |

Choose full acceptance for changes to rendering, platform adapters, window positioning, DPI, Settings, Creator, installer/package contents, input handling, UI harnesses, or core runtime behavior. Run once after the major batch is stable rather than on every intermediate commit. Do not reuse an earlier SHA's successful report for a changed candidate. A tag always builds and tests again; no stale artifact can satisfy release publication.

The release workflow remains read-only for PRs and manual runs. Only the tag-triggered publish job requests write permission, after every matrix job succeeds, and only creates a draft. No automatic public release.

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
