#!/usr/bin/env python3
"""Original Jellyfish #59: native 32 px moonbell and a separate drift proof."""
import argparse
from collections import deque
import hashlib
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageSequence

NATIVE, X_CENTER, FRAME_MS = 32, 15.5, 140
INK, DEEP, VIOLET = "#153044", "#255e70", "#544d74"
SURF, AQUA, SEAFOAM, GLINT = "#3b8690", "#64ada9", "#a3d6bd", "#ddf0d2"

# An 8-pose inhale/relax cycle; changes are authored integer-pixel
# outlines, not rescaling/recentering of a finished frame. The wider
# base is also lower in the compressed phase. Neutral source origin
# and compositor drift offsets are kept independent.
# (bell half-width, top, canopy bottom, inner/outer arm curl)
PULSE = [
    (9, 5, 15, 0), (10, 6, 15, 0), (10, 7, 16, 1), (11, 8, 16, 1),
    (10, 8, 16, 0), (9, 7, 15, -1), (9, 6, 15, -1), (8, 5, 14, 0),
]
DRIFT = [(-1,0), (0,-1), (1,-2), (1,-1), (0,0), (-1,1), (-1,2), (-1,1)]


def bell(radius, top, bottom, curl):
    image=Image.new("RGBA",(NATIVE,NATIVE))
    d=ImageDraw.Draw(image)
    anchor=15-radius
    # Far, inner, and outer threads. Broad eyelet-colored tapered join
    # at bell rim; the open gaps are real transparency, not painted gray.
    for start,bend,tip in (
        (14,13+curl,14+curl), (11,10+curl,11+curl), (8,7+curl,8+curl)
    ):
        trail=[(start,bottom-2),(start,bottom+2),(bend,bottom+5),
               (bend,bottom+7),(tip,bottom+10)]
        for path in (trail,[(31-x,y) for x,y in trail]):
            d.line(path,fill=INK,width=3)
            d.line(path[:-1],fill=VIOLET)
            d.point(path[-1],fill=SURF)
            d.point((path[0][0],bottom+1),fill=SURF)  # dark-mode skirt-to-thread join
    # Continuous 3-step bell hood and tucked-under skirt.
    # Draw perimeter in order around top and bottom rather than across
    # the internal centerline: pixel left/top -> mirrored top -> right -> bottom.
    top_edge=[(anchor,bottom-2),(anchor,top+5),(anchor+2,top+3),
              (10,top+1),(13,top),(18,top),(21,top+1),
              (29-anchor,top+3),(31-anchor,top+5),(31-anchor,bottom-2)]
    hem=[(29-anchor,bottom-1),(26-anchor,bottom),(17,bottom),(14,bottom),
         (anchor+5,bottom),(anchor+2,bottom-1)]
    d.polygon(top_edge+hem, fill=INK)
    colored=[(anchor+1,bottom-3),(anchor+1,top+5),(anchor+3,top+3),
             (11,top+2),(14,top+1),(17,top+1),(20,top+2),
             (28-anchor,top+3),(30-anchor,top+5),(30-anchor,bottom-3),
             (27-anchor,bottom-2),(17,bottom-1),(14,bottom-1),(anchor+4,bottom-2)]
    d.polygon(colored, fill=SURF)
    d.polygon([(anchor+3,top+5),(11,top+3),(15,top+2),(19,top+3),
               (26-anchor,top+5),(24,bottom-3),(17,bottom-2),
               (11,bottom-2),(anchor+3,bottom-4)], fill=AQUA)
    d.line([(anchor+2,bottom-2),(anchor+6,bottom-1),(23-anchor//2,bottom-1),
            (29-anchor,bottom-2)], fill=DEEP)
    # Short broken highlights curve with canopy, without full-white flashes.
    d.line([(10,top+4),(12,top+3),(14,top+3)],fill=SEAFOAM)
    d.line([(11,top+4),(12,top+4)],fill=GLINT)
    d.line([(17,top+3),(18,top+3),(20,top+4)],fill=SEAFOAM)
    d.line([(13,bottom-4),(14,bottom-3),(15,bottom-3)],fill=DEEP)
    d.line([(18,bottom-4),(17,bottom-3)],fill=DEEP)
    d.point((10,bottom-3), fill=SEAFOAM)
    d.point((21,bottom-3), fill=SEAFOAM)
    return image


def silhouette(im):
    a=im.getchannel("A")
    assert {i for i,n in enumerate(a.histogram()) if n}=={0,255}
    mask={(x,y) for y in range(NATIVE) for x in range(NATIVE) if a.getpixel((x,y))}
    assert mask
    queue=deque([next(iter(mask))])
    seen=set(queue)
    while queue:
        x,y=queue.popleft()
        for u,v in [(1,0),(-1,0),(0,1),(0,-1),(1,1),(-1,-1),(1,-1),(-1,1)]:
            p=x+u,y+v
            if p in mask and p not in seen:
                seen.add(p); queue.append(p)
    assert seen==mask, f"{len(mask-seen)} disconnected foreground pixels"
    # All cells retain >=2 transparent rows/columns even after drift.
    bx=a.getbbox()
    assert all(x>=2 for x in bx[:2]) and all(x<=NATIVE-2 for x in bx[2:]), bx
    avg=sum(x for x,_ in mask)/len(mask)
    return avg, mask, bx


def move(im,pos):
    canvas=Image.new("RGBA", im.size)
    canvas.paste(im,pos)
    return canvas


def upscale(im, px):
    z=im.resize((px,px),Image.Resampling.NEAREST)
    assert z.resize((NATIVE,NATIVE),Image.Resampling.NEAREST).tobytes()==im.tobytes()
    return z


def bg(im,px):
    board=Image.new("RGBA",(px,px),"#192833")
    line=ImageDraw.Draw(board)
    u=px//16
    for x in range(0,px,u):
        for y in range(0,px,u):
            if (x//u+y//u)%2:
                line.rectangle((x,y,x+u-1,y+u-1),fill="#283f48")
    board.alpha_composite(upscale(im,px))
    return board.convert("RGB")


def sha(im):
    return hashlib.sha256(im.tobytes()).hexdigest()


def highsvg(im,path):
    text=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128" width="128" height="128" shape-rendering="crispEdges">','<g id="body">']
    for y in range(NATIVE):
        x=0
        while x<NATIVE:
            p=im.getpixel((x,y))
            end=x+1
            while end<NATIVE and im.getpixel((end,y))==p:
                end+=1
            if p[3]:
                text.append(f'<rect x="{x*4}" y="{y*4}" height="4" width="{(end-x)*4}" fill="#{p[0]:02x}{p[1]:02x}{p[2]:02x}"/>')
            x=end
    path.write_text("\n".join(text+['</g>','</svg>','']),encoding="utf-8")


def build(out):
    out.mkdir(parents=True,exist_ok=True)
    pulse=[bell(*p) for p in PULSE]
    drift=[move(im,xy) for im,xy in zip(pulse,DRIFT)]
    raw=[silhouette(x) for x in pulse]
    shifted=[silhouette(x) for x in drift]
    assert all(abs(avg-X_CENTER)<=0.15 for avg,_,_ in raw)
    for (avg,s,_),(shift,t,_),(dx,dy) in zip(raw,shifted,DRIFT):
        assert abs(shift-avg-dx)<1e-9 and {(x+dx,y+dy) for x,y in s}==t
    assert len({sha(im) for im in pulse})==8
    assert len({sha(im) for im in drift})==8
    motion=[len(raw[i][1]^raw[(i+1)%8][1]) for i in range(8)]
    assert 5<=min(motion)<=max(motion)<=125, motion
    offset_diffs=[max(abs(p[0]-q[0]),abs(p[1]-q[1])) for p,q in zip(DRIFT,DRIFT[1:]+DRIFT[:1])]
    assert max(offset_diffs)==1
    pulse[0].save(out/"master-32.png")
    upscale(pulse[0],128).save(out/"master-128.png")
    highsvg(pulse[0],out/"master.svg")
    for px in [128,256]:
        sheet=Image.new("RGBA",(4*px,2*px))
        for i,im in enumerate(pulse):
            sheet.paste(upscale(im,px),(i%4*px,i//4*px))
        sheet.save(out/f"pulse-sheet-{px}.png")
        for tag,frames,duration in [("pulse",pulse,FRAME_MS),("drift",drift,FRAME_MS),
                                    ("slow-drift",drift,2*FRAME_MS)]:
            show=[bg(im,px) for im in frames]
            output=out/f"{tag}-{px}.gif"
            show[0].save(output,save_all=True,append_images=show[1:],duration=duration,loop=0,disposal=2)
            with Image.open(output) as g:
                decoded=[(sha(i.convert("RGB")),i.info["duration"]) for i in ImageSequence.Iterator(g)]
                assert g.info["loop"]==0 and g.size==(px,px) and len(decoded)==8
                assert len({p for p,_ in decoded})==8 and all(d==duration for _,d in decoded)
    review=Image.new("RGB",(512,294),"#192833")
    d=ImageDraw.Draw(review)
    for i,im in enumerate(pulse):
        x,y=128*(i%4),147*(i//4)
        review.paste(bg(im,128),(x,y))
        d.text((x+10,y+130),f"pulse {i+1}",fill=GLINT)
    review.save(out/"contact-sheet.png")
    receipt={"issue":59,"candidate":"original Moonbell Jellyfish only",
             "status":"master-and-pulse/drift-study-only","native":32,"preview":[128,256],
             "pulse_ms":140,"slow_drift_preview_ms":280,"sampling_frames":8,
             "ground_y":"not applicable: swimmer centerline study",
             "measured_static_x_centres":[round(o[0],6) for o in raw],
             "measured_drift_x_centres":[round(o[0],6) for o in shifted],
             "exact_drift_pixel_translation":DRIFT,
             "adjacent_and_wrap_pulse_mask_diff":motion,
             "original_pixels":[sha(im) for im in pulse]}
    (out/"receipt.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(receipt))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("out",type=Path)
    build(p.parse_args().out)
