#!/usr/bin/env python3
"""Original 32 px Red Panda design, walk and curled rest studies for issue #5."""
import argparse
from collections import deque
import hashlib
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageSequence

N, GROUND, SPEED = 32, 27, 140
INK, BOOT, OCHRE = "#282331", "#49303c", "#9b4f40"
RUSSET, FUR, GOLD = "#b95d45", "#dc8152", "#eda777"
CREAM, LIGHT, BEIGE = "#f3d8b5", "#fff1ce", "#bd896f"
# near front, near hind, far front, far hind, tail tip bob. Four separately
# planned native frames: stride, pass, opposite stride, opposite pass.
# Relative pivots stay fixed; support points are not derived by rescaling.
WALK = [
    ((10,25,9,27),(23,25,25,27),(14,25,15,26),(20,25,18,26),0),
    ((12,24,13,25),(20,25,19,27),(11,25,9,27),(23,24,24,25),-1),
    ((13,24,15,26),(19,24,18,26),(10,25,9,27),(22,25,24,27),0),
    ((10,24,10,25),(22,25,24,27),(12,25,13,27),(20,24,18,25),1),
]
REST = [(0,0),(-1,0),(-1,-1),(0,1)]


def artwork(kind, phase=0):
    im=Image.new("RGBA",(N,N))
    d=ImageDraw.Draw(im)

    def poly(xs,c,dx=0,dy=0):
        d.polygon([(x+dx,y+dy) for x,y in xs],fill=c)

    def ln(xs,c,w=1,dx=0,dy=0):
        d.line([(x+dx,y+dy) for x,y in xs],fill=c,width=w)

    def dot(x,y,c):
        d.point((x,y),fill=c)

    sleeping=kind=="sleep"
    breath,ear=REST[phase] if sleeping else (0,0)
    state=WALK[phase] if kind=="walk" else (
        (11,25,10,27),(21,25,22,27),(13,25,14,26),(20,25,20,27),0,
    )
    front,hind,far_front,far_hind,tip=state
    if not sleeping:
        # Tail shapes taper very little toward a fluffy curled tip.
        poly([(20,17),(22,14),(24,14),(25,12),(27,9+tip),
              (29,9+tip),(30,11+tip),(30,16),(28,20),(25,22),(22,22)],INK)
        poly([(21,17),(23,15),(25,14),(26,11),(28,10+tip),(29,11+tip),
              (29,16),(27,19),(25,21),(23,20)],FUR)
        poly([(27,10+tip),(29,10+tip),(29,12+tip),(28,13),(26,12)],BOOT)
        poly([(25,14),(27,13),(29,14),(29,16),(28,17),(25,16)],RUSSET)
        poly([(23,17),(25,16),(27,18),(27,19),(25,20),(23,19)],OCHRE)
        ln([(24,16),(25,15),(26,15)],GOLD)
        ln([(26,13),(27,12),(28,12)],GOLD)

        def leg(nx,ny,pose,far):
            kx,ky,ex,ey=pose
            ln([(nx,ny),(kx,ky),(ex,ey-1)],INK,3)
            ln([(nx,ny),(kx,ky),(ex,ey-1)],BOOT if far else OCHRE)
            poly([(ex-1,ey-1),(ex+1,ey-1),(ex+1,ey),(ex-2,ey)],INK)
            if not far:
                ln([(ex-1,ey-1),(ex,ey-1)],BEIGE)
        leg(13,21,far_front,True)
        leg(20,21,far_hind,True)
        poly([(9,16),(14,14),(19,14),(23,16),(24,20),(22,23),(16,24),
              (12,23),(9,21)],INK)
        poly([(10,17),(14,15),(19,15),(22,16),(23,20),(21,22),(16,23),
              (12,22),(10,20)],RUSSET)
        ln([(14,16),(18,16),(21,17)],GOLD)
        ln([(12,21),(15,22),(18,22)],OCHRE)
        poly([(11,18),(13,18),(14,20),(12,22),(10,21)],BOOT)
        leg(11,21,front,False)
        leg(20,21,hind,False)
        x,y=0,0
    else:
        # Curled rest has the exact same palette and facial shape,
        # but hips and legs tuck into a stable, low cradle.
        poly([(10,21),(15,17+breath),(21,16+breath),(24,17+breath),
              (26,20),(25,23),(23,25),(16,26),(10,25)],INK)
        poly([(12,21),(16,18+breath),(21,17+breath),(24,18+breath),
              (25,20),(24,23),(21,24),(15,25),(11,24)],RUSSET)
        ln([(17,18+breath),(21,18+breath),(23,19+breath)],GOLD)
        x,y=0,6

    # The white ear rims, slanted eye stripes and small square muzzle
    # are specific to this species, not borrowed Cat/Fox art.
    poly([(5,13),(5,9+ear),(7,8+ear),(9,9),(10,11),(12,10),
          (13,9),(16,8+ear),(17,9),(17,13),(16,15),(16,17),(14,20),
          (10,21),(7,20),(4,19),(2,17),(3,15)],INK,x,y)
    poly([(6,10+ear),(7,9+ear),(8,10),(8,12),(6,12)],CREAM,x,y)
    poly([(14,10),(16,9+ear),(16,12),(14,13)],CREAM,x,y)
    poly([(5,14),(7,12),(10,11),(13,11),(15,12),(16,14),
          (15,17),(14,18),(10,20),(7,19),(5,18),(4,16)],FUR,x,y)
    ln([(7,12),(9,12),(10,12)],GOLD,dx=x,dy=y)
    poly([(5,15),(7,13),(9,13),(8,15),(7,16),(4,17)],CREAM,x,y)
    poly([(10,13),(12,12),(14,13),(15,15),(12,15),(11,14)],LIGHT,x,y)
    poly([(5,17),(7,16),(8,17),(7,19),(5,18),(3,17)],CREAM,x,y)
    ln([(3,16),(4,16),(5,16)],BOOT,dx=x,dy=y)
    if sleeping:
        ln([(8,14),(9,15),(11,15),(12,14)],BOOT,dx=x,dy=y)
        ln([(5,18),(7,19),(8,19)],BEIGE,dx=x,dy=y)
    else:
        ln([(8,14),(9,14),(9,15)],BOOT,dx=x,dy=y)
        dot(8+x,14+y,LIGHT)
        dot(12+x,14+y,BOOT)
        ln([(10,17),(12,16),(13,16)],OCHRE,dx=x,dy=y)

    if sleeping:
        # Layer tail over paws and muzzle-edge, not over the closed eyes.
        poly([(22,23),(25,21),(27,20+breath),(29,20+breath),(30,21+breath),
              (30,24),(28,26),(24,27),(13,27),(10,26),(9,25),(10,24),
              (15,25),(20,24)],INK)
        poly([(23,23),(26,22),(28,21+breath),(29,22+breath),(29,24),
              (27,25),(24,26),(13,26),(11,25),(16,26),(20,25)],FUR)
        poly([(28,21+breath),(29,22+breath),(29,23),(28,24),(26,23)],BOOT)
        poly([(23,24),(26,23),(26,25),(24,26),(22,26)],OCHRE)
        poly([(17,26),(20,25),(21,25),(21,26)],RUSSET)
        ln([(11,25),(13,25),(15,26)],GOLD)
    return im


def full_mask(im):
    a=im.getchannel("A")
    assert {i for i,n in enumerate(a.histogram()) if n}=={0,255}
    mask={(x,y) for y in range(N) for x in range(N) if a.getpixel((x,y))}
    q=deque([next(iter(mask))])
    part=set(q)
    while q:
        u,v=q.popleft()
        for x,y in [(1,0),(-1,0),(0,1),(0,-1),(1,1),(-1,-1),(1,-1),(-1,1)]:
            p=u+x,v+y
            if p in mask and p not in part:
                part.add(p);q.append(p)
    assert part==mask, f"detached pixel count: {len(mask-part)}"
    b=a.getbbox()
    assert b[0]>=1 and b[1]>=1 and b[2]<=31 and b[3]-1==GROUND,b
    return mask


def scale(im,size):
    out=im.resize((size,size),Image.Resampling.NEAREST)
    assert out.resize((N,N),Image.Resampling.NEAREST).tobytes()==im.tobytes()
    return out


def checker(im,size):
    plate=Image.new("RGBA",(size,size),"#242831")
    d=ImageDraw.Draw(plate)
    u=size//16
    for x in range(0,size,u):
        for y in range(0,size,u):
            if (x//u+y//u)%2:
                d.rectangle((x,y,x+u-1,y+u-1),fill="#373a48")
    plate.alpha_composite(scale(im,size))
    return plate.convert("RGB")


def sha(im):
    return hashlib.sha256(im.tobytes()).hexdigest()


def svg(im,file):
    xml=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128" width="128" height="128" shape-rendering="crispEdges">','<g id="body">']
    for y in range(N):
        x=0
        while x<N:
            p=im.getpixel((x,y))
            end=x+1
            while end<N and im.getpixel((end,y))==p:
                end+=1
            if p[3]:
                c=f"#{p[0]:02x}{p[1]:02x}{p[2]:02x}"
                xml.append(f'<rect x="{x*4}" y="{y*4}" height="4" width="{(end-x)*4}" fill="{c}"/>')
            x=end
    file.write_text("\n".join(xml+['</g>','</svg>','']),encoding="utf-8")


def build(out):
    out.mkdir(parents=True,exist_ok=True)
    master=artwork("idle")
    walk=[artwork("walk",i) for i in range(4)]
    rest=[artwork("sleep",i) for i in range(4)]
    diff={}
    support={}
    for name,images in [("walk",walk),("sleep",rest)]:
        masks=[full_mask(im) for im in images]
        diff[name]=[len(a^b) for a,b in zip(masks,masks[1:]+masks[:1])]
        support[name]=[sorted(x for x,y in m if y==GROUND) for m in masks]
        if name=="sleep":
            assert all(part==support[name][0] for part in support[name])
        else:
            for foot_x,(front,hind,far_front,far_hind,_) in zip(support[name],WALK):
                for x,y in (front[2:],hind[2:],far_front[2:],far_hind[2:]):
                    if y==GROUND:
                        assert x in foot_x, "authored stance foot must actually contact the line"
                    else:
                        assert y<GROUND, "swing foot fell through the line"
        assert len({sha(i) for i in images})==4
        for size in (128,256):
            plate=Image.new("RGBA",(size*2,size*2))
            for i,im in enumerate(images):
                plate.paste(scale(im,size),(size*(i%2),size*(i//2)))
            plate.save(out/f"{name}-sheet-{size}.png")
            views=[checker(im,size) for im in images]
            path=out/f"{name}-{size}.gif"
            views[0].save(path,save_all=True,append_images=views[1:],duration=SPEED,loop=0,disposal=2)
            with Image.open(path) as gif:
                decoded=[(sha(im.convert("RGB")),im.info["duration"]) for im in ImageSequence.Iterator(gif)]
                assert gif.size==(size,size) and gif.info["loop"]==0
                assert len(decoded)==4 and len({digest for digest,_ in decoded})==4
                assert all(ms==SPEED for _,ms in decoded)
    full_mask(master)
    assert min(diff["walk"])>=8 and min(diff["sleep"])>=1
    master.save(out/"master-32.png")
    scale(master,128).save(out/"master-128.png")
    svg(master,out/"master.svg")
    preview=Image.new("RGB",(5*128,2*147),"#242831")
    label=ImageDraw.Draw(preview)
    for y,frames in enumerate(([master,*walk],rest)):
        for x,im in enumerate(frames):
            preview.paste(checker(im,128),(x*128,y*147))
            label.text((x*128+12,y*147+131),("master" if x==0 else f"walk {x}") if y==0 else f"sleep {x+1}",fill=CREAM)
    preview.save(out/"contact-sheet.png")
    proof={"issue":5,"candidate":"Red Panda only","status":"review-alone, no shipped mascot",
           "native_size":32,"ground_row":GROUND,"preview":[128,256],
           "frames_per_clip":4,"frame_duration_ms":SPEED,"adjacent_and_wrap_alpha_changes":diff,
           "ground_row_opaque_columns":support,
           "provenance":"original integer-pixel polygons, no Cat/Fox or modern Panda/Raccoon reuse",
           "pose_sha256":[sha(im) for im in [master,*walk,*rest]]}
    (out/"receipt.json").write_text(json.dumps(proof,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(proof))


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("out",type=Path)
    build(cli.parse_args().out)
