# P0 cross-platform rendering audit — release gate

## Baseline
main 5f7dbcb1cb10c89513294851e3fa41f740b8980a; v0.4.3 source tag eba2aa2dcdb7e14e3834ddb0db3bbfa45b2b2d5c. Main is three commits ahead, with documentation/preview changes only. Installer selects platform archive from GitHub releases and verifies SHA256. Actual released archives were not retrieved or executed; source equivalence is not binary equivalence.

## Changes and rationale
- Old runner used softbuffer 0.4.8 (XRGB contract) for pet, bubble and ball. Candidate replaces those non-Windows paths with premultiplied alpha presentation via Cocoa CGImage/CALayer and X11 depth-32 visuals. Windows UpdateLayeredWindow path is retained.
- Cocoa clear nonopaque window, no shadow, all-Spaces/stationary/fullscreen auxiliary behavior, no hide-on-deactivation. Invalidate cached frame on unocclusion, resize and scale changes. Exact gesture reproduction and focus behavior still require a physical Mac.
- Use actual framebuffer dimensions for resampling; distinguish Cocoa logical coordinates from backing pixels. Choose real monitor rectangles, clamp fully into usable bounds when possible, recover after display removal. Cocoa NSScreen.visibleFrame and X11 EWMH work-area intersection; monitor-specific panel reservations can be more complex on Linux.
- Handle failed presentation without unwrap; cache successful frames only; retry initialization outside redraw. X11 requires a usable compositing manager and 32-bit visual. Explicit X11/XWayland fallback instead of claiming native Wayland positioning; no native Wayland layer-shell implementation.
- Regression tests added for premultiplied RGBA, X11 byte order, display gaps, negative coordinates/display removal and oversize placement. Not executed: no Rust toolchain in audit environment.
- Windows full-screen detection remains Windows-only; Linux and macOS automatic fullscreen hiding is not certified.

## Independent evidence (not an application execution)
Xvfb + picom, C/Xlib protocol probe: no compositor selection owner before starting picom; owner 2097156 after start. Depth-32 visual 0x40. PutImage/readback: 00000000, 80000080, ff00ff00. Desktop screenshot samples: background/transparent (136,68,34), half-alpha (68,34,145), opaque (0,255,0). PASS for this protocol probe only. Screenshot SHA256 37808ba79b468e59a67baadc87b0bd672d971b24f80785de7b4ec3f42f6f8a5c. No DIYPets runtime, native macOS, or real Wayland session execution. Do not equate this with release acceptance.

## Upstream references
- https://docs.rs/softbuffer/0.4.8/softbuffer/struct.Buffer.html
- https://docs.rs/winit/0.30.13/winit/window/struct.Window.html
- https://developer.apple.com/documentation/appkit/nswindow/collectionbehavior
- https://developer.apple.com/documentation/appkit/nsscreen/visibleframe
- https://developer.apple.com/documentation/quartzcore/calayer
- https://specifications.freedesktop.org/wm-spec/latest/
- https://wayland.app/protocols/xdg-shell
- https://wayland.app/protocols/wlr-layer-shell-unstable-v1

## Mandatory acceptance (all pending except independent X11 probe)
Run from candidate checkout, on Windows, macOS and Linux:
```sh
cargo fmt --all -- --check
cargo test --locked --all-targets
cargo clippy --locked --all-targets -- -D warnings
python scripts/validate_sprites.py
cargo build --locked --release
target/release/diypets --version
target/release/diypets --check-builtins
target/release/diypets doctor
```
On Windows use .exe as needed. Capture exact head, toolchain, OS, GPU/compositor, logs, exit status and screenshots. Install released v0.4.3 in an isolated destination for before/after comparison; never overwrite live settings for testing. Validate candidate installation artifact separately.

Native acceptance matrix: all five embedded pets (Highland Cow, Dog, Polar Bear, Goat, Stegosaurus); stationary, walk, sleep, drag, resize, toss, window ledges, bubble, ball, multi-pet, click-through, quiet mode, tray, MCP, settings and creator; transparent and contrasting light/dark backgrounds; no stale pixels; no black rectangle; edge tests on each screen, negative origin, gap, external monitor disconnect, mixed DPI, dock/panel. macOS: Mission Control, three/four-finger Space switching, Show Desktop, Stage Manager, fullscreen enter/exit, lock/unlock, hide/unhide, minimize, focus other apps, repeated transitions; ensure intentional hide stays hidden and keyboard focus is not stolen. Linux: real GNOME/KDE X11, XWayland on GNOME/KDE, composited X11, no compositor, native Wayland without XWayland; check explicit failure and no orphan background runner. Measure idle CPU/RSS and sustained 8-pet animation. Windows native parity and packaging smoke. Record exact failures instead of marking untested cells pass.

## Existing work / branch safety
PRs 77 and 79 are stacked Windows-runtime/Ubuntu packaging work and overlap Cargo manifests, runner and release files. Reconcile after review; do not overwrite. PR 78 WinGet and 80 backlog have no runner overlap; 75 converter is separate. 15–18 are experimental. 72 closed unmerged, preserve its unique work. All ten existing non-main branches had unique commits versus audited main. None qualify for ancestry-safe deletion. Do not merge, release, or delete anything as part of this audit.

## Follow-up: CI defect-escape postmortem

The production CI before this repair had five workflow files:
- .github/workflows/ci.yml: three-platform cargo test and Clippy, syntax/fixture installer tests, headless MCP test, optional size benchmark. The format check used "|| true". These are not visual acceptance. The existing test job can succeed even if no real pet ever appears.
- .github/workflows/visual-validation.yml: runs scripts/validate_sprites.py on asset changes. It decodes XML, inspects corners/foot baselines and generates sprite-sheet GIFs; it never launches a native runner. Source-only renderer edits do not trigger it.
- .github/workflows/release.yml: each matrix job built, archived, checksummed and uploaded directly to a release, without requiring the other platforms to pass or launching installed executables.
- .github/workflows/packages.yml: package manifest syntax/validation, not installed graphical behavior.
- .github/workflows/update-readme.yml: unrelated README update.

Prior CI run 48105585155 had successful Windows and Linux Build & Test jobs and cancelled macOS build and installer jobs; none establish visual acceptance. Latest release tag remains v0.4.3. No evidence of a native graphical acceptance gate on main.

### Repaired gates
- Release workflow now also runs on renderer/asset changes in pull requests, checks out exact candidate SHA, packages the real binaries, checks archive hashes, extracts them, verifies the installed executable hash against the built executable, and launches that extracted executable.
- X11 test configures Xvfb **and** picom/Openbox, verifies the compositor selection owner, and locates the actual runner by PID/window title.
- Windows uses native window enumeration; Cocoa uses Quartz window bounds and requires screen recording/accessibility permission. Missing graphical permissions fail the gate.
- Native screenshot comparisons check corners, foreground coverage, matching decoded source frames (including mirrored frames), color blending and physical window movement. Native mouse drag and live size setting reload are asserted. All five shipped packs are enumerated. Video is captured from the real desktop while the harness runs. No generated sprite GIF counts as native evidence.
- New oracle has ten isolated negative controls, executed locally on exact Git blob 8da533aa8849e99a7bdcd82ef93635d89a5db0b7: absent sprite, black/white rectangle, offscreen bounds, clipped corner, stationary window, frozen sprite, missing extremities, wrong artwork and incorrect alpha all rejected.
- Upload test evidence even on failure; archives only eligible if native acceptance succeeds. Draft creation occurs in a separate tag-only job requiring every platform build/acceptance job and checking all three archived checksums. No automatic publication. This does not bypass the remaining physical gesture acceptance requirements.
- Follow-up runtime changes: aspect-preserving fitted width for oversized non-Windows sprites; constrain dragging; native macOS visibility uses orderFrontRegardless/orderOut only on intentional transitions, not makeKeyAndOrderFront (verified in winit 0.30.13 source); accessory activation policy; invalidate on resume; X11 global pointer query for drag/follow-cursor.

### Explicitly not certified
This workflow implements a native graphical smoke gate, not the entire physical interaction matrix. Real trackpad gestures, Stage Manager, monitor removal/rotation/mixed DPI, actual native Wayland, all individual animation states, community/custom artwork, overlay alpha tests, tray quit, and performance comparison remain required before publication. Source changes have not been compiled locally because there is no Rust toolchain/network. The candidate CI run is the first compilation and native test opportunity; do not label it passed until results arrive. Existing Windows packaging and Ubuntu candidate branches overlap and must be reconciled before release. No release or tag was created.

## Native transition coverage expansion (candidate, not yet certified)

The earlier e53cf97 candidate completed the macOS five-pack native acceptance and standard three-platform CI. Linux and Windows graphical jobs failed; b10bf51 fixed observed backdrop and input-target defects, then added nonzero-display ceiling tests. Main has since incorporated the security and website fixes.

New required hosted checks:
- Mac: foreground retention, actual Mission Control with a contrasting witness window, synthetic Dock gesture Mission Control and Spaces (create a disposable second Space using the Dock's Accessibility tree), synthetic Show Desktop, source-artwork presence during transitions and registered source-artwork recovery after them. A command returning success is not a pass; the witness must change and the actual pet must be visible. The test-only dockswipe source is pinned to commit 1a761f6f47bdb3259bdbac5d207fefd82fe364d8 and verified by Git blob a71b45511d7aa45fa52e5746a86fe3859e22914d before compilation. This injector uses private fields and does not support macOS 27's HID payload; no production dependency or claim of physical trackpad coverage. Inability to observe a transition fails acceptance.
- Linux: compositor selection checked while running, all pets hidden and surfaces discarded on loss, restored without changing runner PID when selection returns; intentional hide remains authoritative. Polling bounds detection latency, not a zero-frame compositor-loss guarantee.
- Linux: a separate authenticated Xorg dummy-driver display with two genuine RandR outputs. Native XTEST drag must cross to the second monitor horizontally and vertically, then removing the actual output must recover the pet on the remaining monitor with valid artwork. The exact RandR fixture passed 12 local attach/remove transitions; the packaged Rust runner and Mac gesture code still require CI.
- Tests that change display topology or desktop Spaces operate only on the disposable CI desktop; do not run them against a daily-use desktop.

References: Apple NSWindow collection behavior (https://developer.apple.com/documentation/appkit/nswindow/collectionbehavior-swift.struct), Apple's Mission Control and Spaces guides (https://support.apple.com/guide/mac-help/view-open-windows-spaces-mission-control-mh35798/mac), EWMH compositor selection ownership (https://specifications.freedesktop.org/wm/latest/ar01s08.html), Chromium Xorg dummy fixture (https://chromium.googlesource.com/chromium/src/+/lkgr/testing/xvfb.py), Hammerspoon Accessibility-based Spaces setup (https://www.hammerspoon.org/docs/hs.spaces.html), dockswipe limitations (https://github.com/oomol-lab/dockswipe).

Physical acceptance still required before publishing: Mac real three/four-finger trackpad gestures including rapid/cancelled gestures, Stage Manager on/off, external displays with different backing scales, actual hotplug and sleep/wake; Linux GNOME/KDE composited X11/XWayland and real monitor hotplug; Windows physical mixed-DPI and native installer interaction. Record OS, display topology, exact tested archive hash and video/screenshots for each. Native Wayland is explicitly unsupported; a successful X11 test is not a Wayland pass. Do not treat a synthetic input pass as hardware certification.

### Installed Settings and Creator native UI gate

The new native UI harness runs both exact installed application binaries on all three hosted platforms. An opt-in local read-only geometry/state probe (DIYPETS_UI_TEST_DIR) identifies visible widgets from their actual egui response rectangles. The harness uses OS mouse and keyboard input, not direct widget callbacks; asserts disk persistence, exact undo/redo body hashes, exported XML/image files, navigation and screenshots. The probe has no network listener or input commands and stays inactive in ordinary launches. Failures retain screenshots, state reports and logs; native runner acceptance still runs independently. New checks are not certified until executed on the latest candidate.

Coverage: Settings three tabs, add/dismiss/clear herd, six system/behavior toggle round trips, two sliders; Creator seven tabs, clear/draw/undo/redo, costume duplicate/capture, slice-mode switching, sandbox ball/reset, metadata entry and local pack export. Remaining: complete native file-dialog/import/export journeys, menus and modal cancellation, keyboard-only accessibility, all individual editing tools, all herd limits and error states, visual baseline/layout comparisons at multiple window sizes and DPI, installed custom pack playback, performance and physical gesture/device verification. Hosted simulation cannot certify actual hardware input.

### Reader-free UI acceptance follow-up

See [native UI coverage inventory](native-ui-coverage.md) for explicit coverage and remaining cases. Added real native dialog journeys, Settings selection and herd capacity, Studio tool selection/shortcuts, exact save/open round trip, PNG and sheet import, XML/GIF export, modal cancellation, native close and exported custom pet playback. Previous run a237cd9 passed all five mascots and all six Mac transition checks; Linux passed all five mascots and live compositor recovery; RandR test incorrectly assumed spawn on primary when secondary was already attached. Start on single output before attaching the second. Windows goat artwork mismatch (RGB error 39.50 vs allowed 38) remains unresolved; retain failing screenshot/coordinates without weakening threshold. Latest expanded UI tests require compilation and execution.
