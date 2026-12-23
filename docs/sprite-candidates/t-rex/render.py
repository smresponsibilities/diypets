#!/usr/bin/env python3
"""T-Rex #52: original pixel master and one unapproved sprint timing study."""
import argparse
from collections import deque
import hashlib
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageSequence

GRID, CONTACT, CADENCE = 32, 28, 140
INK, SHADE, OCHRE, GOLD = "#20202b", "#8c4936", "#cf7644", "#efa95d"
SUN, BONE, MOSS, TEAL, EYE = "#f8ce7c", "#fff0ce", "#2d5855", "#459177", "#fbffaf"
# near, far, vertical bob. Coordinates are whole native pixels. Contact and
# flight are authored poses, never detected and re-normalized after rendering.
POSES = (
    ((16, 20, 13, 23, 11, 27, 9, 28), (20, 20, 22, 22, 25, 24, 25, 25), 0),
    ((16, 18, 17, 22, 19, 24, 18, 25), (20, 18, 18, 22, 15, 24, 14, 25), -2),
    ((16, 20, 18, 23, 21, 25, 21, 26), (20, 20, 17, 24, 15, 27, 12, 28), 0),
    ((16, 19, 14, 22, 11, 24, 9, 25), (20, 19, 22, 22, 23, 24, 23, 25), -1),
)


def frame(pose=None):
    im = Image.new("RGBA", (GRID, GRID))
    d = ImageDraw.Draw(im)
    near, far, bob = pose or (
        (16, 20, 16, 24, 14, 27, 12, 28), (20, 20, 20, 22, 21, 26, 19, 28), 0,
    )

    def points(flat, dy=0):
        return [(flat[i], flat[i+1]+dy) for i in range(0,len(flat),2)]

    def leg(coords, main, cap):
        x0,y0,x1,y1,x2,y2,x3,y3 = coords
        d.line([(x0,y0),(x1,y1),(x2,y2)], fill=INK, width=4)
        d.line([(x0,y0),(x1,y1),(x2,y2)], fill=main, width=2)
        d.polygon([(x2-1,y2-1),(x2+1,y2-1),(x2+1,y2),(x3+2,y3),
                   (x3,y3),(x3-2,y3),(x3-2,y3-1)], fill=INK)
        d.line((x3-1,y3-1,x3+1,y3-1), fill=cap)

    def body(poly, color):
        d.polygon(points(poly,bob), fill=color)

    def line(poly,color):
        d.line(points(poly,bob), fill=color)

    leg(far, SHADE, OCHRE)
    # Counterweight tail, dorsal fold, and compact trunk.
    body((17,17,20,15,23,15,26,14,28,13,30,11,30,13,28,16,24,19,21,21,18,21),INK)
    body((18,17,21,16,24,16,27,14,28,14,26,17,23,18,20,20),OCHRE)
    line((20,16,23,16,26,15),SUN)
    line((22,18,24,17,25,17),SHADE)
    body((11,10,15,11,17,13,20,14,22,16,22,19,20,22,17,24,14,23,12,21,
          11,18,9,16,8,14),INK)
    body((12,12,15,12,17,14,20,15,21,17,21,19,19,21,17,22,14,22,12,20,
          12,17,10,15),OCHRE)
    body((13,14,16,15,18,17,18,19,17,21,14,21,13,19,13,17,11,16),TEAL)
    line((13,16,15,17,16,19),MOSS)
    line((16,15,17,15,19,16),SUN)
    # Raised forelimb and claws identify a tyrannosaur rather than the old Raptor.
    line((14,15,12,17,10,17,9,16),INK)
    line((14,16,12,17,10,17),SUN)
    line((10,17,9,17,9,16),BONE)
    leg(near, OCHRE, SUN)
    # Left-facing broad blunt snout, thick hinge, tiny fang.
    body((1,10,3,8,7,8,8,6,12,6,14,8,16,10,16,13,14,15,9,16,
          7,15,4,15,2,14,1,13),INK)
    body((2,10,4,9,8,9,9,7,12,7,14,9,15,11,14,13,11,14,7,14,
          5,13,2,13),GOLD)
    line((3,10,5,10,7,9,9,9),SUN)
    body((2,13,6,13,7,14,10,14,10,15,7,15,4,14,2,14),SHADE)
    line((2,12,5,12,7,13,10,13),INK)
    line((6,12,6,13),BONE)
    line((10,9,12,9,13,10),SHADE)
    line((9,9,11,9,11,10),INK)
    line((10,10,10,10),EYE)
    line((3,11,3,11),INK)
    line((12,12,13,11),OCHRE)
    return im


def digest(image):
    return hashlib.sha256(image.tobytes()).hexdigest()


def alpha_body(im):
    alpha = im.getchannel("A")
    support = {(x,y) for y in range(GRID) for x in range(GRID) if alpha.getpixel((x,y))}
    assert support
    corners = [(0,0),(GRID-1,0),(0,GRID-1),(GRID-1,GRID-1)]
    assert all(k not in support for k in corners)
    assert {i for i,n in enumerate(alpha.histogram()) if n} == {0,255}
    seen = {next(iter(support))}
    q = deque(seen)
    while q:
        x,y = q.popleft()
        for dx,dy in ((1,0),(-1,0),(0,-1),(0,1),(1,1),(1,-1),(-1,1),(-1,-1)):
            k=(x+dx,y+dy)
            if k in support and k not in seen:
                seen.add(k)
                q.append(k)
    assert seen == support, f"detached alpha pixels: {len(support-seen)}"
    b = alpha.getbbox()
    assert b[0] >= 1 and b[1] >= 1 and b[2] <= 31 and b[3] <= 31
    return b, support


def expanded(im, size):
    big = im.resize((size,size), Image.Resampling.NEAREST)
    assert big.resize((GRID,GRID),Image.Resampling.NEAREST).tobytes() == im.tobytes()
    return big


def board(im, size):
    p = Image.new("RGBA", (size,size), "#213037")
    d = ImageDraw.Draw(p)
    m = size//16
    for x in range(0,size,m):
        for y in range(0,size,m):
            if (x//m+y//m)%2:
                d.rectangle((x,y,x+m-1,y+m-1), fill="#344248")
    p.alpha_composite(expanded(im,size))
    return p.convert("RGB")


def nearest_svg(src,target):
    lines=[ '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128" width="128" height="128" shape-rendering="crispEdges">', '<g id="body">' ]
    for y in range(GRID):
        x=0
        while x<GRID:
            c=src.getpixel((x,y))
            end=x+1
            while end<GRID and src.getpixel((end,y))==c:
                end+=1
            if c[3]:
                lines.append(f'<rect x="{x*4}" y="{y*4}" width="{(end-x)*4}" height="4" fill="#{c[0]:02x}{c[1]:02x}{c[2]:02x}"/>')
            x=end
    target.write_text("\n".join(lines+['</g>','</svg>','']),encoding="utf-8")


def run(out):
    out.mkdir(parents=True,exist_ok=True)
    master=frame()
    sheet=[frame(p) for p in POSES]
    bounds,support=zip(*(alpha_body(im) for im in [master,*sheet]))
    nr=[b[3]-1 for b in bounds]
    assert nr == [CONTACT, CONTACT, 25, CONTACT, 25], nr
    delta=[len(support[i+1]^support[((i+1)%4)+1]) for i in range(4)]
    assert min(delta)>=10,delta
    assert len({digest(i) for i in [master,*sheet]})==5
    assert all(im.getpixel((10,10+bob))[3]==255 for im,(_,_,bob) in zip(sheet,POSES))
    master.save(out/"master-32.png")
    expanded(master,128).save(out/"master-128.png")
    nearest_svg(master,out/"master.svg")
    for size in [128,256]:
        proof=[board(i,size) for i in sheet]
        path=out/f"sprint-{size}.gif"
        proof[0].save(path,save_all=True,append_images=proof[1:],duration=CADENCE,loop=0,disposal=2)
        with Image.open(path) as gif:
            assert gif.size==(size,size) and gif.n_frames==4 and gif.info["loop"]==0
            decoded=[(digest(i.convert("RGB")),i.info["duration"]) for i in ImageSequence.Iterator(gif)]
        assert len({checksum for checksum,_ in decoded})==4 and all(ms==CADENCE for _,ms in decoded)
        raw=Image.new("RGBA",(size*2,size*2))
        for i,img in enumerate(sheet):
            raw.paste(expanded(img,size),(size*(i%2),size*(i//2)))
        raw.save(out/f"sprint-sheet-{size}.png")
    proof=[board(i,128) for i in [master,*sheet]]
    strip=Image.new("RGB",(640,151),"#213037")
    d=ImageDraw.Draw(strip)
    for i,(img,name) in enumerate(zip(proof,["master","contact A","flight A","contact B","flight B"])):
        strip.paste(img,(i*128,0))
        d.text((i*128+11,132), name, fill=BONE)
    strip.save(out/"contact-sheet.png")
    receipt={"issue":52,"candidate":"T-Rex (not legacy Raptor #41)","status":"master-and-sprint-study-only",
             "native":32,"preview":[128,256],"ground_rows":nr,"duration_ms":140,
             "source_pixels":{str(i):digest(im) for i,im in enumerate([master,*sheet])},
             "next_and_loop_alpha_changes":delta,
             "rights":"new integer-pixel polygons; no legacy Raptor assets used"}
    (out/"receipt.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(receipt))


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out",type=Path)
    run(parser.parse_args().out)
