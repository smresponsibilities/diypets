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
