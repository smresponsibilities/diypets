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
| Actions → Run workflow, main and matching draft_tag | Waits for exact main CI (up to 90 minutes), then runs native matrix and creates draft |
| Same dispatch with publish_all checked | After draft, verifies all assets and Cargo package, then publishes GitHub and crates.io |
| Push a release tag `v*` | Yes, mandatory before draft assets |

Choose full acceptance for changes to rendering, platform adapters, window positioning, DPI, Settings, Creator, installer/package contents, input handling, UI harnesses, or core runtime behavior. Run once after the major batch is stable rather than on every intermediate commit. Do not reuse an earlier SHA's successful report for a changed candidate. A tag always builds and tests again; no stale artifact can satisfy release publication.

The release workflow remains read-only for PRs and manual acceptance-only runs. The tag-triggered and explicit browser-draft routes request write permission only after every matrix job succeeds. Public publication requires the explicit `publish_all` input; the default remains draft-only.

## Browser-only release (no local build or tag commands)

1. Prepare the version in Cargo.toml, Cargo.lock and CHANGELOG.md on main. The release request may be started while standard CI is queued; the preflight waits up to 90 minutes and stops if the exact CI fails, is cancelled, or main advances.
2. Open [Release and native graphical acceptance](https://github.com/smresponsibilities/diypets/actions/workflows/release.yml), choose Run workflow on main, and enter the exact stable tag (for example `v0.4.4`). Leaving it empty performs read-only acceptance.
3. The workflow checks current main, matching version and changelog, latest successful exact-SHA CI and all ten required jobs in the same attempt. It builds and tests the unchanged three-platform matrix, verifies the exact archives and checks main and CI again. It creates a lightweight tag at the tested SHA (or safely reuses the identical tag if no release exists), then uploads seven assets to a draft with changelog notes.
4. With `publish_all` unchecked, inspect the [draft release](https://github.com/smresponsibilities/diypets/releases) and publish it from GitHub when satisfied. With `publish_all` checked, the dispatch itself is the explicit publication request: the final `publish-crate` job verifies all seven draft assets byte-for-byte, runs `cargo publish --locked --dry-run`, verifies exact CI again, obtains a short-lived trusted publisher credential, publishes the GitHub release and then runs `cargo publish --locked`. Existing releases, including drafts, are not overwritten. If a draft upload fails partway, inspect the incomplete draft and exact tag before any cleanup/retry; the workflow refuses to overwrite it. An existing identical lightweight tag without a release can be reused. Do not delete published tags or releases.

The GitHub Actions token creates the tag within this run, so a second tag-triggered build is not required. No extra secret is needed for this GitHub release path. For the full pipeline, one-time setup: create the GitHub environment `crates-io`, restrict it to main and configure any desired reviewer protection. On [crates.io crate settings](https://crates.io/crates/diypets/settings), register the trusted publisher owner `smresponsibilities`, repository `diypets`, workflow `release.yml`, environment `crates-io`. No permanent Cargo token is used. See [official trusted publishing guide](https://github.com/rust-lang/crates-io-auth-action). If authentication or package verification fails, the GitHub draft remains unpublished. If Cargo publication fails after the GitHub release goes public, inspect the registry and rerun only the failed final job if the version is definitely absent. An existing crate version blocks another publication; never delete or retag a public release. GitHub's Actions token does not trigger ordinary release-event workflows, so external package-catalog updates remain separate. Physical-device acceptance is still distinct from hosted testing.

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

## Release v0.4.4 native-readiness regression

Run [48660147846](https://github.com/smresponsibilities/diypets/actions/runs/48660147846) passed all ten standard jobs and Windows acceptance; all five built-in mascots passed on Linux and macOS. macOS Creator failed before PNG import because the AX-role readiness check ran before the picker was visibly presented; the final screenshot showed the exact PNG already selected. The Linux Creator passed 87 checkpoints, then the custom-playback capture was byte-identical in pixels to its background. This is evidence of absent artwork at the sampled instant, not proof that persistent rendering is correct.

The harness now waits for a stable foreground native panel with unique actual action controls before input; it can accept an explicitly selected exact filename/path but still verifies the real returned path and all pixel/state changes. It never sends repeated shortcuts. The custom backdrop is lowered once after the native window maps. Only a completely unchanged backdrop before the first source-artwork-verified frame may wait within a five-second startup window; a persistent blank or a blank after verified paint still fails, as do opaque and incorrect artwork. The eight required samples and motion checks remain. New readiness tests run in standard and native CI. Linux release acceptance additionally runs the actual Cargo packaging dry run before any tag or draft creation. Physical-device verification and a new exact-head hosted native run are still required before certification.

Follow-up hosted regression: run 48666815161 caught a host-dependent test fixture (Windows Path converted the macOS POSIX path) and Cargo's uncommitted staged copies. Use PurePosixPath explicitly in the macOS fixture; move Cargo dry-run to its own clean-checkout job in parallel with native builds and make draft publication depend on both. Do not use --allow-dirty or --no-verify. The Linux topology diagnostic runs only after capture dependencies and archive extraction actually succeeded, avoiding misleading missing-tool failures.

### macOS picker readiness follow-up

Run 48667743043 passed standard CI, Windows and Linux native acceptance (including custom playback and topology), and the clean-checkout Cargo dry run. Both macOS failure screenshots show the correct native picker with enabled Cancel and disabled Open, and both tracebacks fail in the new readiness predicate before any dialog action. The evidence cannot distinguish the overly strict workspace activation check, unstable full-control signature, or subsecond AX polling gap. Replace those three requirements with the owned focused native dialog plus its unique enabled Cancel button, repeated stable observations with a bounded cross-process polling gap, and diagnostics on timeout. The actual requested Open/Save/Cancel remains unique and enabled at invocation, and returned paths, artwork and state assertions remain mandatory. A new exact-head Mac run is required.

### Publication guard audit (before first live publication)

The Cargo package job now shares the exact preflight dependency rather than running while rejected CI is queued. A full publication dispatch confirms the version is absent from crates.io before spending native runner time. Read-only API requests retry only transient network failures, rate limiting and selected 5xx responses, with bounded per-request timeouts; authentication failures and mutations are not retried. The seven-file release verifier rejects extra/missing/duplicate files, nonregular files, zero-byte uploads, checksum paths other than the expected archive basename, and mismatched content digests. The final publication job compares the exact downloaded release bytes and checks that its source checkout remains clean. Both draft-only and legacy tag routes verify the local artifact set. Run the new deterministic decision and filesystem tests in routine CI. No publishing credentials are needed for the fixture tests. A successful hosted native run and live trusted publishing remain separate gates.

### X11 focus transition and owned picker cleanup

Run 48669832055 revealed a second, independent Linux UI-harness race: the X11 active-window property transiently returned ID 0 while opening the corrupt-PNG fixture. The trace raised BadWindow before the picker was ready; subsequent mascot baseline screenshots visibly contain the orphan Zenity window. The X11 predicate now rejects absent/zero/destroyed/unmapped/wrong-owner or changed active IDs and polls again; it catches only the specific BadWindow race, preserving the actual dialog and returned-path assertions. Linux test application processes start in a dedicated session; cleanup reaps their own picker descendants even when the parent exited, never touching other application sessions. Six regression tests include real subprocess orphan cleanup and unrelated-session preservation; no backdrop threshold was changed.
