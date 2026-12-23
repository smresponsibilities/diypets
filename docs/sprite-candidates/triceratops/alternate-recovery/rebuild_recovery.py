"""Regenerate the review-only Triceratops landing-to-stand alternate.

The generated sheet is an immutable art input. Import samples its four panels
at integer 5:1, drops sub-50% alpha (pixel cutout), and translates the whole
tile to authored contact marks. No product pack, XML, or earlier art is changed.
"""
from __future__ import annotations

import argparse
from collections import deque
from hashlib import sha256
import importlib.util
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageSequence

HERE=Path(__file__).resolve().parent
RAW_SHA256="3b8658a42c1ecb1bdc9ec793dc0c24790824ca20be27eeefd7db5abe02580ea4"
SOURCE_SIZE=(1254,1254)
SIZE=(128,128)
# Output row 106 follows the authentic aerial/contact pose at row 94. The next
# three poses share GroundY 119. X adjustments align selected near-forehoof
# clusters in panels 2–4; after import all land near x=31.
PANEL_EDITS=((-8,106),(0,119),(-5,119),(1,119))
TAGS=("Unfold", "Brace", "Push up", "Settle")
DURATIONS=[100,100,110,130,150,380]


def motion_helper(path):
    spec=importlib.util.spec_from_file_location("tri_motion_roles",path)
    if spec is None or spec.loader is None:
        raise ValueError("missing motion-role proof helper")
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def split(raw):
    if raw.size!=SOURCE_SIZE or raw.mode!="RGBA":
        raise ValueError("unexpected original generated sprite source")
    result=[]
    for n,(dx, floor) in enumerate(PANEL_EDITS):
        x,y=n%2*627,n//2*627
        native=raw.crop((x,y,x+625,y+625)).resize((125,125),Image.Resampling.NEAREST)
        px=[(r,g,b,255) if a>=128 else (0,0,0,0) for r,g,b,a in native.get_flattened_data()]
        native.putdata(px)
        bbox=native.getbbox()
        if bbox is None:
            raise ValueError("empty candidate")
        dy=floor-(bbox[3]-1)
        if not (3<=bbox[0]+dx and 3<=bbox[1]+dy and bbox[2]+dx<=125 and bbox[3]+dy<=125):
            raise ValueError("contact placement clips or touches the padded tile border")
        fresh=Image.new("RGBA",SIZE)
        fresh.paste(native,(dx,dy))
        result.append(fresh)
    return result


def active(tile):
    return {(x,y) for y in range(128) for x in range(128) if tile.getpixel((x,y))[3]>=128}


def components(pts):
    left=set(pts)
    groups=[]
    while left:
        q=deque([left.pop()]); n=0
        while q:
            x,y=q.popleft();n+=1
            for dx in (-1,0,1):
                for dy in (-1,0,1):
                    p=x+dx,y+dy
                    if p in left:
                        left.remove(p);q.append(p)
        groups.append(n)
    return sorted(groups,reverse=True)


def front_toes(tile):
    # The first pale hoof patch spans approximately five near-floor columns.
    # Do not use the horns/frill as landing evidence.
    bright=[]
    for x in range(20,40):
        for y in range(116,120):
            r,g,b,a=tile.getpixel((x,y))
            if a>=128 and r>170 and g>150 and b>90:
                bright.append(x)
    if not bright: raise ValueError("missing planted toe landmark")
    return round(sum(bright)/len(bright),2)


def checker(tile,dark=False):
    colors=("#474451","#575564") if dark else ("#eee2cc","#f4e9d4")
    im=Image.new("RGBA",SIZE,colors[0]);d=ImageDraw.Draw(im)
    for y in range(0,128,8):
        for x in range(0,128,8):
            if (x//8+y//8)%2: d.rectangle((x,y,x+7,y+7),fill=colors[1])
    im.alpha_composite(tile)
    return im.convert("RGB")


def write_movie(output,frames,delays):
    colors=[checker(f).quantize(colors=256,method=Image.Quantize.FASTOCTREE,dither=Image.Dither.NONE) for f in frames]
    colors[0].save(output,save_all=True,append_images=colors[1:],duration=delays,loop=0,disposal=2,optimize=False)
    with Image.open(output) as preview:
        actual=[(p.convert("RGB").tobytes(),p.info["duration"]) for p in ImageSequence.Iterator(preview)]
        if preview.info.get("loop")!=0 or actual!=[(f.convert("RGB").tobytes(),d) for f,d in zip(colors,delays)]:
            raise ValueError("GIF playback changed after encoding")


def contact(frames):
    out=Image.new("RGB",(768,358),"#272431");d=ImageDraw.Draw(out)
    labels=["48 / original"]+list(TAGS)+["0 / original"]
    for y,dark,headline in [(0,False,"LANDING TO STAND / SIX POSES AT 128 PX / REVIEW ONLY"),
                            (174,True,"SAME POSES ON DARK CHECKERS / ORIGINAL ANCHORS AT ENDS")]:
        d.text((8,y+7),headline,fill="#fbf3e8")
        for i,f in enumerate(frames):
            out.paste(checker(f,dark),(128*i,y+25))
            d.text((128*i+6,y+156),labels[i],fill="#fbf3e8")
    return out


def export(role,cleaner_path,source,generated,out):
    if sha256(generated.read_bytes()).hexdigest()!=RAW_SHA256:
        raise ValueError("generated sprite image hash changed")
    module=role.cleaner(cleaner_path)
    atlas,states=role.gather(module,source)
    a=atlas.crop(module.bbox(48))
    b=atlas.crop(module.bbox(0))
    with Image.open(generated) as im:
        generated_poses=split(im)
    for tile in generated_poses:
        if len(components(active(tile)))!=1:
            raise ValueError("floating component after pixel cutout")
    toes=[front_toes(t) for t in [*generated_poses[1:],b]]
    if max(toes)-min(toes)>4:
        raise ValueError("planted toe drift exceeds the four-pixel review cap")
    frames=[a,*generated_poses,b]
    out.mkdir(parents=True,exist_ok=True)
    sheet=Image.new("RGBA",(256,256))
    for i,f in enumerate(generated_poses):
        sheet.paste(f,(i%2*128,i//2*128))
    sheet.save(out/"05-alternate-recovery-4up.png")
    contact(frames).save(out/"recovery-contact.png")
    write_movie(out/"alternate-recovery.gif",frames,DURATIONS)
    # Compare the same archived landing handoff to current XML recovery, including
    # the three repeated hard-fall poses. It is evidence only, never replaced.
    old=[a,*[atlas.crop(module.bbox(n)) for n in states[6]["cells"]],b]
    write_movie(out/"archived-recovery-handoff.gif",old,[100,150,150,150,380])
    receipt={
      "source_commit":module.SOURCE,"source_io_sha256":module.EXPECTED,"generated_png_sha256":RAW_SHA256,
      "anchor_source_tiles":[48,0],"candidate_has_not_replaced_runtime":True,
      "candidate_cutout_and_integer_sample":"Nearest 5:1, alpha >=128, whole pose contact placement only",
      "contact_anchor_x":[*toes],
      "alpha_bottom_y":[max(y for x,y in active(t)) for t in frames],
      "movie_duration_ms_per_frame":DURATIONS,
      "alternate_panel_frames":[sha256(t.tobytes()).hexdigest() for t in generated_poses],
      "archived_recovery_state":states[6]["cells"],
    }
    (out/"recovery-receipt.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
    return receipt


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source-dir",type=Path,required=True)
    p.add_argument("--cleaner",type=Path)
    p.add_argument("--role-module",type=Path)
    p.add_argument("--generated-art",type=Path,default=HERE/"generated-recovery-4up.png")
    p.add_argument("--out",type=Path,default=HERE)
    a=p.parse_args()
    role=a.role_module or HERE.parent/"motion-roles"/"rebuild.py"
    clean=a.cleaner or HERE.parents[3]/"scripts"/"validate_triceratops_candidate.py"
    print(export(motion_helper(role),clean,a.source_dir,a.generated_art,a.out))
