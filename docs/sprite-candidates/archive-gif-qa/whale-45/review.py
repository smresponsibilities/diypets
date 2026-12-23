"""Review Whale #45's tail motion without touching the animation or its timing."""
from __future__ import annotations

import argparse
from collections import deque
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageSequence

HERE = Path(__file__).resolve().parent
REFS = HERE.parents[2] / "sprite-references" / "45"
SIZE = (128,128)
PINS = {
    "walk.gif":"225e7bf743591a47673b9065034bcd40c110a0ef25702d3987b0fd85cd16f7cf",
    "preview.gif":"91d3b0a1402592c884001ca3e883854e6292746c987feb9b112dbc6ecf0f27f0",
}
DELAY_OFFSETS = (420,2528,4968,7396,9726,12173,14483,17063)
TAIL_COLUMNS = (98,101,104)


def load(folder, name):
    raw = (folder/name).read_bytes()
    if sha256(raw).hexdigest() != PINS[name]:
        raise ValueError(f"source bytes changed: {name}")
    return raw


def timing_pairs(walk, preview):
    if len(walk) != len(preview):
        raise ValueError("source streams have different lengths")
    differences = tuple(i for i,(a,b) in enumerate(zip(walk,preview)) if a!=b)
    if differences!=DELAY_OFFSETS:
        raise ValueError("sources differ outside eight reviewed delay offsets")
    for p in differences:
        prefix = walk[p-4:p]
        if prefix[:3]!=b"\x21\xf9\x04" or (walk[p:p+2],preview[p:p+2])!=(b"\x0e\x00",b"\x12\x00"):
            raise ValueError("not the reviewed 140/180ms GIF control delay")
    return [[i,walk[i]*10,preview[i]*10] for i in differences]


def decode(data,delay):
    with Image.open(BytesIO(data)) as im:
        if im.format!="GIF" or im.size!=SIZE or im.info.get("loop")!=0:
            raise ValueError("unexpected playback dimensions or loop")
        frames=[]
        for f in ImageSequence.Iterator(im):
            if f.info["duration"]!=delay:
                raise ValueError("unexpected decoded delay")
            frames.append(f.convert("RGBA"))
    if len(frames)!=8: raise ValueError("not eight frames")
    return frames


def foreground(frame):
    return {(x,y) for y in range(128) for x in range(128) if frame.getpixel((x,y))[3]}


def components(points):
    unseen=set(points); groups=[]
    while unseen:
        q=deque([unseen.pop()]); size=0
        while q:
            x,y=q.popleft();size+=1
            for dy in (-1,0,1):
                for dx in (-1,0,1):
                    n=x+dx,y+dy
                    if n in unseen:
                        unseen.remove(n);q.append(n)
        groups.append(size)
    return sorted(groups,reverse=True)


def tail_trace(points,col):
    return [sum(y for _,y in tail)/len(tail)
            for p in points if (tail:=[(x,y) for x,y in p if x>=col])]


def delta(a,b):
    return sum(x!=y for x,y in zip(a.get_flattened_data(),b.get_flattened_data()))


def analyze(walk,preview):
    timings=timing_pairs(walk,preview)
    frames=decode(walk,140)
    other=decode(preview,180)
    if [a.tobytes() for a in frames]!=[b.tobytes() for b in other]:
        raise ValueError("decoded pose mismatch")
    points=[foreground(f) for f in frames]
    if any({(0,0),(127,0),(0,127),(127,127)}&p for p in points):
        raise ValueError("nontransparent corner")
    tail={}
    for x in TAIL_COLUMNS:
        trace=tail_trace(points,x)
        if len(trace)!=8:
            raise ValueError("missing tail sample")
        ds=[trace[(i+1)%8]-trace[i] for i in range(8)]
        top=max(range(8),key=lambda i:abs(ds[i]))
        tail[str(x)]={"mean_y":[round(p,3) for p in trace],
                     "wrap_magnitude_y":round(abs(ds[-1]),3),
                     "max_step_magnitude_y":round(abs(ds[top]),3),
                     "max_step_frames_1_based":[top+1,(top+1)%8+1]}
    return frames, {
        "source_sha256":PINS,
        "delay_byte_offsets_zero_based_and_durations_ms":timings,
        "matching_rgba_poses":len(set(f.tobytes() for f in frames)),
        "components_8_connected_sizes":[components(p) for p in points],
        "alpha_bbox_right_bottom_exclusive":[list(f.getbbox()) for f in frames],
        "rgba_pixels_changed_wrap":delta(frames[-1],frames[0]),
        "rgba_pixels_changed_largest_adjacent":max(delta(a,b) for a,b in zip(frames,frames[1:])),
        "tail_mean_y_by_minimum_column":tail,
        "edited_playback":False,
        "runtime_waterline_or_atlas_verified":False,
    }


def diagnostic(frames):
    bg="#202831"
    out=Image.new("RGB",(576,340),bg)
    d=ImageDraw.Draw(out)
    d.text((12,8),"HUMPBACK WHALE / TAIL RISE VS LOOP WRAP / NATIVE 128 PX",fill="#fcf7eb")
    for i,(n,label) in enumerate(((5,"6  tail down"),(6,"7  tail up"),(7,"8  tail up"),(0,"1  tail up"))):
        left=8+i*144
        start=48
        for row,base in enumerate(("#f2ebdb","#51606d")):
            cell=Image.new("RGB",SIZE,base)
            cell.paste(frames[n],mask=frames[n].getchannel("A"))
            out.paste(cell,(left,start+row*136))
            d.line((left+101,start+row*136,left+101,start+row*136+9),fill="#b56a43",width=2)
            d.line((left+101,start+row*136+118,left+101,start+row*136+127),fill="#b56a43",width=2)
        d.text((left+4,30),label,fill="#f4efe5")
    d.text((10,321),"6 to 7: full kick.  8 to 1: tail stays up. Orange margin marks the sampled tail region.",fill="#fcf7eb")
    return out


def ordered_sheet(frames, data):
    strip=Image.new("RGBA",(128*8,128))
    card=Image.new("RGB",(128*8,370),"#202831")
    d=ImageDraw.Draw(card)
    d.text((8,8),"WHALE / EIGHT AUTHORED SWIM POSES / 128 PX / 140 MS WALK, 180 MS PREVIEW",fill="#f7efe0")
    trace=data["tail_mean_y_by_minimum_column"]["101"]["mean_y"]
    for n,f in enumerate(frames):
        x=n*128
        strip.paste(f,(x,0))  # store binary alpha and RGB, without compositing
        for start,base in ((28,"#f2ebdb"),(186,"#51606d")):
            canvas=Image.new("RGB",SIZE,base)
            canvas.paste(f,mask=f.getchannel("A"))
            card.paste(canvas,(x,start))
            d.text((x+5,start+131),f"{n+1}  tail y {trace[n]:.1f}",fill="#f7efe0")
    d.text((8,346),"POSE 6 TO 7: UPSTROKE 17.4 PX   /   SEAM 8 TO 1: 2.5 PX",fill="#f7efe0")
    return strip,card


def write_loop(frames,duration,path):
    """Map exact colors into per-frame palettes; reserve 255 for binary alpha."""
    indexed=[]
    for frame in frames:
        pixels=list(frame.get_flattened_data())
        colors=sorted({p[:3] for p in pixels if p[3]})
        if len(colors)>255 or any(p[3] not in (0,255) or (p[3]==0 and p[:3]!=(0,0,0)) for p in pixels):
            raise ValueError("source frame cannot be represented without changing RGBA")
        lookup={rgb:i for i,rgb in enumerate(colors)}
        palette=[value for c in colors for value in c]
        im=Image.new("P",SIZE)
        im.putpalette(palette+[0]*(768-len(palette)))
        im.putdata([lookup[p[:3]] if p[3] else 255 for p in pixels])
        indexed.append(im)
    indexed[0].save(path,format="GIF",save_all=True,append_images=indexed[1:],duration=duration,
                    loop=0,disposal=2,transparency=255,background=255,optimize=False)
    reread=decode(path.read_bytes(),duration)
    if [f.tobytes() for f in frames]!=[f.tobytes() for f in reread]:
        raise ValueError("generated loop does not round-trip exactly")


def export(source,dest):
    frames,receipt=analyze(load(source,"walk.gif"),load(source,"preview.gif"))
    dest.mkdir(parents=True,exist_ok=True)
    diagnostic(frames).save(dest/"whale-tail-diagnostic.png")
    strip,card=ordered_sheet(frames,receipt)
    strip.save(dest/"swim-8x128.png")
    card.save(dest/"swim-playback-proof.png")
    receipt["regenerated_review_gifs"]={}
    for duration in (140,180):
        name=f"swim-review-{duration}ms.gif"
        write_loop(frames,duration,dest/name)
        receipt["regenerated_review_gifs"][name]={"duration_ms_per_frame":duration,
            "sha256":sha256((dest/name).read_bytes()).hexdigest(),"exact_rgba_roundtrip":True}
    (dest/"receipt.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
    return receipt


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path,default=REFS)
    p.add_argument("--out",type=Path,default=HERE)
    args=p.parse_args();export(args.source,args.out)
