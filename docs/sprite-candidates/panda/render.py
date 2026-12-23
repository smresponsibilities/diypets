#!/usr/bin/env python3
"""Panda #53: native-pixel original biped, wave, and seated handling studies."""
import argparse
from collections import deque
import hashlib
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageSequence

GRID, GROUND, DELAY = 32, 28, 140
P = dict(ink="#1f242f", black="#303443", sash="#434655", coat="#796f72",
         pearl="#eee5d0", chalk="#d0c4b5", sun="#fff3dc",
         rose="#d09586", leaf="#679357", stump="#426750", lime="#c2d289",
         glint="#fff2aa")

# (stem foot X/Y, stem tip X/Y, near support hand X/Y, head dip, mouth)
STAGES = (
    (9, 25, 5, 13, 11, 21, 0, False),
    (10, 24, 4, 12, 12, 20, 0, False),
    (11, 24, 5, 13, 13, 19, 1, True),
    (9, 26, 6, 14, 11, 22, 0, False),
)


def sprite(mode, phase=0):
    im=Image.new("RGBA",(GRID,GRID))
    d=ImageDraw.Draw(im)

    def poly(coords,c,dx=0,dy=0):
        d.polygon([(x+dx,y+dy) for x,y in coords],fill=P[c])

    def oval(box,c,dx=0,dy=0):
        x,y,x2,y2=box
        d.ellipse((x+dx,y+dy,x2+dx,y2+dy),fill=P[c])

    def line(coords,c,width=1,dx=0,dy=0):
        d.line([(x+dx,y+dy) for x,y in coords],fill=P[c],width=width)

    sitting=mode=="sit"
    lean=STAGES[phase][6] if sitting else 0
    # The far paw is darker and never detaches from the shoulder.
    if not sitting:
        if mode=="wave":
            poly([(18,14),(21,13),(23,12),(24,8),(24,7),(26,7),(27,9),
                  (27,13),(25,17),(22,19),(20,19)],"ink")
            line([(21,16),(24,14),(25,9)],"sash",2)
            line([(25,9),(25,10),(26,10)],"coat")
        else:
            oval((17,15,25,24),"ink")
            oval((18,16,23,22),"sash")
        poly([(18,22),(23,22),(24,25),(24,27),(23,28),(18,28),
              (17,27),(17,25)],"ink")
        line([(19,27),(22,27)],"sash")
        poly([(13,23),(17,23),(18,26),(18,28),(11,28),(10,27),
              (11,25)],"ink")
        line([(12,27),(16,27)],"coat")
        oval((11,13,23,26),"ink")
        oval((12,14,22,25),"pearl")
        oval((15,16,22,23),"sun")
        line([(21,22),(20,24),(17,24)],"chalk")
        oval((11,14,21,19),"black")
        oval((9,15,15,22),"ink")
        oval((10,16,14,21),"sash")
        line([(10,19),(11,20)],"coat")
    else:
        # Seated hips meet the same floor, while the folded knees sit higher.
        oval((12,14,25,27),"ink")
        oval((13,15,24,26),"pearl")
        oval((14,16,22,24),"sun")
        oval((12,15,23,20),"black")
        oval((18,22,26,28),"ink")
        oval((19,23,25,27),"sash")
        line([(21,26),(23,26)],"coat")
        oval((9,23,18,28),"ink")
        oval((10,24,16,27),"sash")
        line([(11,26),(13,27)],"coat")

    # Shared head and ear shapes, offset left and limited to one native pixel dip.
    x,y=(0,lean+1) if sitting else (0,0)
    oval((6,4,12,10),"ink",x,y)
    oval((7,5,10,8),"sash",x,y)
    oval((17,4,23,10),"ink",x,y)
    oval((18,5,21,8),"sash",x,y)
    oval((6,6,22,18),"ink",x,y)
    oval((7,7,21,17),"pearl",x,y)
    oval((8,7,19,14),"sun",x,y)
    oval((19,12,21,15),"chalk",x,y)
    oval((5,12,14,17),"ink",x,y)
    oval((6,12,14,16),"pearl",x,y)
    oval((8,10,12,14),"black",x,y)
    oval((15,10,19,14),"black",x,y)
    line([(10,11),(10,11)],"glint",dx=x,dy=y)
    line([(16,11),(16,11)],"glint",dx=x,dy=y)
    line([(7,13),(8,13)],"rose",dx=x,dy=y)
    poly([(7,14),(9,14),(9,15),(8,15)],"ink",x,y)
    if sitting and STAGES[phase][7]:
        line([(8,16),(10,16)],"ink",dx=x,dy=y)
    else:
        line([(8,16),(9,15)],"coat",dx=x,dy=y)

    if sitting:
        sx,sy,tx,ty,hx,hy,_,_=STAGES[phase]
        # Stem is actually pinched (<=3 px between foot-hand peg and centerline);
        # leaves curl back below the eye patch rather than covering the face.
        line([(sx,sy),(tx,ty)],"ink",3)
        line([(sx,sy),(tx,ty)],"leaf")
        poly([(tx,ty+1),(tx-2,ty),(tx-3,ty-2),(tx-2,ty-3),(tx,ty-1)],"stump")
        poly([(tx+1,ty+3),(tx+3,ty+1),(tx+4,ty+2),(tx+2,ty+4)],"stump")
        line([(tx-2,ty-2),(tx-1,ty-1)],"lime")
        line([(tx+2,ty+3),(tx+3,ty+2)],"lime")
        # Obvious rounded paw travels with the bamboo; root stays volunteered.
        line([(16,17),(14,19),(hx,hy)],"ink",5)
        line([(16,18),(14,19),(hx,hy)],"sash",3)
        oval((hx-2,hy-1,hx+1,hy+1),"black")
        line([(hx-2,hy),(hx-1,hy)],"coat")
        line([(sx,sy-1),(sx,sy-1)],"lime")
    return im


def bbox_guard(im):
    rows={i for i,j in enumerate(im.getchannel("A").histogram()) if j}
    assert rows=={0,255}
    on={(x,y) for y in range(GRID) for x in range(GRID) if im.getpixel((x,y))[3]}
    q=deque([next(iter(on))])
    seen=set(q)
    while q:
        x,y=q.popleft()
        for dx,dy in [(1,0),(0,1),(-1,0),(0,-1),(1,1),(-1,-1),(1,-1),(-1,1)]:
            t=(x+dx,y+dy)
            if t in on and t not in seen:
                q.append(t); seen.add(t)
    assert seen==on, f"detached pixels {on-seen}"
    bx=im.getbbox()
    assert bx[0]>=1 and bx[1]>=1 and bx[2]<=31 and bx[3]-1==GROUND,bx
    return on,bx


def expand(im,px):
    z=im.resize((px,px),Image.Resampling.NEAREST)
    assert z.resize((GRID,GRID),Image.Resampling.NEAREST).tobytes()==im.tobytes()
    return z


def checker(im,px):
    plate=Image.new("RGBA",(px,px),"#202936")
    d=ImageDraw.Draw(plate)
    unit=px//16
    for x in range(0,px,unit):
        for y in range(0,px,unit):
            if (x//unit+y//unit)%2:
                d.rectangle((x,y,x+unit-1,y+unit-1),fill="#354152")
    plate.alpha_composite(expand(im,px))
    return plate.convert("RGB")


def svg(im,path):
    xml=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128" width="128" height="128" shape-rendering="crispEdges">','<g id="body">']
    for y in range(GRID):
        x=0
        while x<GRID:
            c=im.getpixel((x,y)); end=x+1
            while end<GRID and im.getpixel((end,y))==c:
                end+=1
            if c[3]:
                color=f"#{c[0]:02x}{c[1]:02x}{c[2]:02x}"
                xml.append(f'<rect x="{x*4}" y="{y*4}" width="{(end-x)*4}" height="4" fill="{color}"/>')
            x=end
    path.write_text("\n".join(xml+["</g>","</svg>",""]),encoding="utf-8")


def sha(im):
    return hashlib.sha256(im.tobytes()).hexdigest()


def build(out):
    out.mkdir(parents=True,exist_ok=True)
    master=sprite("stand")
    wave=sprite("wave")
    loop=[sprite("sit",i) for i in range(4)]
    frames=[master,wave,*loop]
    b=[bbox_guard(im) for im in frames]
    assert len({sha(im) for im in frames})==6
    # Neither gestures nor hand/head dip can move these visible planted paws.
    assert master.crop((11,26,23,29)).tobytes()==wave.crop((11,26,23,29)).tobytes()
    assert len({sha(im.crop((10,27,26,29))) for im in loop})==1
    differences=[len(b[2+i][0]^b[2+(i+1)%4][0]) for i in range(4)]
    assert min(differences)>=6
    master.save(out/"master-32.png")
    expand(master,128).save(out/"master-128.png")
    expand(wave,128).save(out/"wave-128.png")
    svg(master,out/"master.svg")
    for px in (128,256):
        im=Image.new("RGBA",(px*2,px*2))
        for i,s in enumerate(loop):
            im.paste(expand(s,px),(px*(i%2),px*(i//2)))
        im.save(out/f"handling-sheet-{px}.png")
        src=[checker(i,px) for i in loop]
        target=out/f"handling-{px}.gif"
        src[0].save(target,save_all=True,append_images=src[1:],duration=DELAY,loop=0,disposal=2)
        with Image.open(target) as g:
            rebuild=[(sha(i.convert("RGB")),i.info["duration"]) for i in ImageSequence.Iterator(g)]
            assert g.size==(px,px) and g.info["loop"]==0
            assert len(rebuild)==4 and len({z[0] for z in rebuild})==4
            assert all(z[1]==DELAY for z in rebuild)
    printout=Image.new("RGB",(384,294),"#202936")
    d=ImageDraw.Draw(printout)
    for i,(name,im) in enumerate(zip(("stand","wave","cradle","lift","nibble","lower"),frames)):
        x,y=128*(i%3),147*(i//3)
        printout.paste(checker(im,128),(x,y))
        d.text((x+13,y+130),name,fill=P["sun"])
    printout.save(out/"contact-sheet.png")
    receipt={"issue":53,"candidate":"original standing Panda","status":"master-and-signature-study-only",
             "native":32,"runner_preview":[128,256],"ground_row":GROUND,
             "pose_sha256":[sha(i) for i in frames],"next_and_wrap_alpha_changes":differences,
             "native_gif_frame_time_ms":DELAY,"provenance":"original native polygons; no legacy Bear or Polar Bear pixels"}
    (out/"receipt.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(receipt))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("out",type=Path)
    build(p.parse_args().out)
