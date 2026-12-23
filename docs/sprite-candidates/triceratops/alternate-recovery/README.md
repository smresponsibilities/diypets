# Triceratops alternate recovery: review only

![Original landing and neutral anchor, with four alternate recovery poses between them at native 128px](recovery-contact.png)

- [Play the archived recovery handoff](archived-recovery-handoff.gif): original landing tile 48, existing recovery tiles 49/50/51 (the same RGBA poses as hard-fall 45/46/47), then original neutral tile 0.
- [Play the alternate recovery](alternate-recovery.gif): the same immutable source anchors, but four distinct unfold, brace, push-up and settle poses instead of replaying the fall.
- [Transparent four-pose source sheet](05-alternate-recovery-4up.png): 2×2 native cells. [Raw generated pose input](generated-recovery-4up.png) is separate and immutable. No runtime or old archive bytes replaced.

The alternate stops the visible return to the curled fall pose during recovery. The bottommost visible pixel moves from native row 94 to 106 to 119, then stays on row 119 through the three planted poses and the original stand. The sampled near-forehoof center moves less than two native pixels across the planted handoff. **That measures one foot landmark, not all limbs.** The generated pose widths differ slightly from the original outlines, especially the tail-to-standing handoff. This is a visual review candidate, not a claim of identical model geometry or native-ready motion. The repeated-play seam intentionally resets to the landing anchor; it is not a continuously looping runtime move.

## Art provenance and import

Built-in ImageGen, referenced original #72/cleaned #104 exact cells 48 (last airborne tuck), 0 (neutral stand), 1 (crouch anatomy), and 2 (standing walk identity). Prompt: one transparent two-by-two square sprite sheet, four left-facing poses in order (unfold feet, brace, lift the shoulders, settle toward neutral); same purple/cream pixel-art character, focused cyan eye, gold frill, three horns, original limb proportions, front foot remains planted once it lands, no added background, stars, shadow, or lettering. The generated art is not represented as original archival or hand-authored art. The importer uses integer 5:1 nearest sampling, drops sub-50% alpha from the candidate only, then translates complete cells to the measured contact marks. The original anchor pixels remain untouched. The GIFs are finite-palette previews on light checks; the review sheet holds native RGBA. The original fall/recover XML still governs runtime where applicable.

## Regenerate and verify

Use the same three hash-pinned original files as the [motion-role sheets](../motion-roles/README.md). From this folder with Pillow 13.0.0:

```sh
python -B rebuild_recovery.py --source-dir /tmp/triceratops-source
DIYPETS_TRI_ORIGINAL=/tmp/triceratops-source python -B -m unittest -v test_recovery
ffmpeg -hide_banner -v error -ignore_loop 0 -i alternate-recovery.gif -t 3.2 -vf fps=25 -f null -
```

Five tests passed, including exact 2×2 RGBA readback, contact anchor and transparency checks, palette-decoded GIF and timing parity, rejection of changed input, and byte-identical regeneration of all five derived outputs. FFmpeg independently decoded both clips. Native runtime/GUI, ground-state behavior, memory and art approval remain unverified. See the [machine-readable receipt](recovery-receipt.json).
