# Native UI acceptance inventory

Goal: zero routine manual GUI clicks required for release certification. This is a coverage contract, not evidence that the candidate passes. Hosted CI executes actual extracted binaries with OS mouse/keyboard input, and records screenshots, native file picker events, state and persisted artifacts. Hardware-specific cases can be scheduled on dedicated self-hosted runners when available.

| Area | Executable candidate coverage | Outstanding |
|---|---|---|
| Runner | Five built-ins, transparent backgrounds, movement, real drag, resize; custom export playback | All distinct animation states, native tray/context menu actions, click-through hit tests, overlays, eight-pet motion, intentional hide, clean quit, performance |
| macOS | Mission Control, synthetic Spaces/Show Desktop and focus retention (passed on a237cd9) | Stage Manager, physical trackpad, actual mixed backing scales/hotplug |
| Linux | Compositor loss/restart passed on a237cd9; two real virtual RandR outputs and removal | Final topology run; GNOME/KDE XWayland and real hotplug; native Wayland unsupported |
| Settings | Three tabs, search/selection, herd add/remove/clear/limit, controls and settings persistence, native import cancellation, native close, native compact/normal navigation bounds | Accepted XML/SVG import, remote download/remove/error, all live controls, launch/create buttons, keyboard-only navigation, visual layout comparisons |
| Creator | Seven tabs, ten tool selections and native tool operations (fill, erase, shade, eyedropper, recolor, line, rectangle, oval, marquee copy/delete/paste), B/E shortcuts, drawing/clear/undo/redo, project open/save, PNG cancel/import, costumes, slice mode/import, sandbox ball/reset, XML/GIF/library export, overwrite cancel, unsaved close cancel/discard, native compact/normal navigation bounds | Remaining editing actions, rig joint drag, all animation keyframes, costume effects, remaining file-dialog error branches, keyboard-only focus order, responsive size/DPI visual baselines |
| Distribution | Exact archive and binary hashes; installer script checks | All native package manager install/update/uninstall paths |

## Evidence rules

Each required action needs a native input path plus an independent postcondition: on-disk output, actual pixel content, geometry, persisted state or native window event. An observed widget location alone is not a pass. Native file picker acceptance requires an actual active OS dialog and the selected path; cancellation must return None. No mock file picker is allowed. Missing capabilities or permissions block the corresponding test rather than silently skipping it. Do not count generic screenshots as visual baseline comparisons.

## Release rule

Until every required scope is automated and green on the exact candidate, this inventory is incomplete. Physical input/hardware-only cases require dedicated equipment; they must be reported separately from hosted automation. No release certification from a synthetic gesture test alone.

Compact and normal viewport tests request OS-managed window resizing and require every tracked navigation rectangle to remain visible and nonoverlapping. They are not yet golden-image comparisons. Settings header now uses two wrapping rows; saving/reopening a Studio project clears its dirty flag only on success. These are candidate changes pending CI.

A machine-readable hosted checkpoint contract now rejects a nominally successful report that lacks any currently required case, uses a different commit, or references missing screenshots. This contract does not silently count the outstanding inventory as completed. The exact layout oracle passed a local positive test and five negative controls (missing, disabled, clipped, offscreen, overlap). An independent Openbox window exposed an initial maximization issue; clearing the EWMH maximized flags before resize produced three exact requested sizes. Full app execution is still pending.

## When the full suite runs

See [CI execution policy](ci-execution-policy.md). Full native acceptance is intentionally one-shot on the `full-native-ui` label, manual dispatch, or mandatory release tags. Normal CI is unchanged. Current runner evidence exposed initial unmapped/unfocused windows and Windows OpenGL 1.1; the candidate now waits for mapped/focused windows and provisions a digest-verified app-local Mesa driver on Windows. No new complete app acceptance is claimed.

The candidate additionally checks exact fill/erase/shade/color/shape/copy-paste results, corrupt PNG/project rejection without artwork changes, actual SVG import, reserved built-in ID rejection, overwrite acceptance and animated social GIF. Metadata edits now set the dirty flag. These require native execution; they do not imply coverage of every action or unenumerated edge case.

Fast standard CI now compiles every native Python harness and exercises the evidence contract's nine negative cases plus the existing pixel/registration/drag/opaque-artwork controls without starting a GUI. The isolated `--pet` diagnostic argument permits baseline failures to be recorded for every mascot separately; the normal full gate still runs all five.

Run 48420951866 regression follow-up: Linux picker screenshot shows real Zenity window with default title; test now checks mapped active window and descendant process. Windows search waits for actual widget focus; macOS sliders use sustained track drags. X11 queries active RandR CRTCs at 200ms intervals, removes redundant local drag movement and records actual pointer and monitor configuration. Cocoa overlay disables application hiding while retaining explicit orderOut behavior. Mac Mission Control disappearance and Windows goat artwork mismatch remain blocking until native evidence passes. No visual thresholds changed. Rust compilation and complete acceptance pending.

Windows goat artifact replay: run 48420951866 artifact 16344035295, exact source XML retrieved from verified packaged artifact 16330278777, Git blob 81077a29b419b634af93ceb4a75a06e5b566c650. At (607,604,128,128), normal source match frame 11 gave 0.91528 IoU and 41.63467 RGB error. Independent bottom-anchored nearest-neighbor model of src/squash.rs matched frame 11 with scale 1.01818 x 0.97391, 0.996055 IoU and 3.10458 error. Windows-only stable-bounds fallback requires IoU >=0.90 and RGB error <=20, stricter than existing 0.68/38; alpha/corner/bounds gate unchanged. Exact new module passed one positive and five negative controls locally. Full runner acceptance still required.
