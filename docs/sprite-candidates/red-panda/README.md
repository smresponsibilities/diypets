# Red Panda #5: original master, walk, and curled rest

**Review-only proposal for the Red Panda option.** This new native 32 px
illustration uses brick cap, cream cheek marks and ear rims, dark boots, and a
broad red-ringed tail. The muted underside stays readable above both warm and
cool checker panels. No pixels are reused from Cat (#23), the missing Fox
archive (#46), the original Raccoon candidate, or the standing Panda (#53).
The file `render.py` contains the hand-authored pixel geometry and palette.

![Original Red Panda idle master, quadruped walk, and low curled rest](contact-sheet.png)

| Stage | Visible evidence | Local verification |
|---|---|---|
| Master | Left-facing, short legs, white mask and upright ring tail | Binary alpha, contiguous silhouette, transparent corners, exactly reversible 32px → 128px nearest-neighbor |
| 1. Walk study | Four distinct quadruped stance/passing drawings; tail subtly counters the stride | Both designated support feet actually touch native row 27 in each frame; swing feet do not pass the line |
| 3. Curled sleep study | Tail folds in front of most paws; muzzle and white cheek visible. Back/tail/ear shift with breathing. | Identical opaque bottom row columns across all four frames; 4–21 foreground pixel differences including wrap |
| Preview | [Walk at 128px](walk-128.gif) · [Walk at 256px](walk-256.gif) · [Sleep at 128px](sleep-128.gif) · [Sleep at 256px](sleep-256.gif) | Each file decodes four distinct 140 ms frames at exact dimensions. [Walk video](walk.mp4) and [sleep video](sleep.mp4) each decoded 126 256px H.264 frames. |

```sh
python docs/sprite-candidates/red-panda/render.py /tmp/red-panda-study
```

By design, a single standing image is the initial idle identity proof; it
does **not** count as a finished idle loop. The two sheets are walk and rest
studies, not four completed Golden Reference sheets. The next step needs
owner sign-off on the master, then full gait, idle/turn/fall/surface,
Red Panda-specific interaction, and production eSheep/Runner/Settings/Studio,
offline package verification and actual per-pet idle RSS proof. No changes
to the five-pack roster, runtime, dependencies, license, or release.
