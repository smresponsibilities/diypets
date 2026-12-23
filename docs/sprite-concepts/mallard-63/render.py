#!/usr/bin/env python3
"""Original mallard art for DIYPets #63. Produces prototypes, not a runtime pack."""
import argparse
from collections import deque
import json
from math import cos, radians, sin
from pathlib import Path

from PIL import Image, ImageDraw, ImageSequence

GRID, TILE = 64, 128
NN = Image.Resampling.NEAREST
INK, DEEP = "#23262d", "#323741"
COAL, SHALE, SILVER = "#4d5151", "#737874", "#9d9d89"
BUFF, CREAM = "#beb8a0", "#ece1c5"
WINE, CHEST, COPPER = "#54332e", "#784338", "#ad6450"
TEAL0, TEAL1, TEAL2, SHEEN = "#10413e", "#196551", "#2d8b65", "#77ad78"
BILL0, BILL1, BILL2 = "#b37833", "#e4a642", "#f6cf65"
FOOT0, FOOT1, FOOT2 = "#9a4832", "#d37239", "#f0a354"
BLUE0, BLUE1, BLUE2 = "#282f66", "#40569d", "#7388c4"


def rotate(pt, pivot, degree):
    x, y = pt
    a,b = pivot
    t=radians(degree)
    return round(a+(x-a)*cos(t)-(y-b)*sin(t)), round(b+(x-a)*sin(t)+(y-b)*cos(t))


def mallard(clip="waddle", phase=0):
    """Draw a shared master on a 64px grid using original component paths."""
    pic=Image.new("RGBA",(GRID,GRID))
    draw=ImageDraw.Draw(pic)
    body_angle = (0,-8,-18,-7)[phase] if clip=="dabble" else 0
    head_angle = (0,-37,-92,-29)[phase] if clip=="dabble" else 0
    neck_bob = (0,1,-1,1)[phase] if clip=="waddle" else 0
    head_shift = (0,-1,1,0)[phase] if clip=="waddle" else 0
    reach_guard = (0,3,4,3)[phase] if clip=="dabble" else 0

    def turned(pt):
        x,y=pt
        a,b=rotate((x+head_shift,y+neck_bob),(24,37),head_angle)
        return a+reach_guard,b

    def poly(c,pts, layer=None):
        if layer == "torso":
            pts=[rotate(pt,(30,44),body_angle) for pt in pts]
        elif layer == "head":
            pts=[turned(pt) for pt in pts]
        draw.polygon(pts,fill=c)

    def dot(c,pt):
        draw.point(turned(pt),fill=c)

    def feet(is_near):
        # Preserve web footprint and swing the shin. Far/near use independent phasing.
        foot_offset = ((0,-4,3,1) if is_near else (0,3,-3,-1))[phase] if clip=="waddle" else 0
        foot_lift = ((0,0,0,-3) if is_near else (0,-3,0,0))[phase] if clip=="waddle" else 0
        base = 0 if is_near else 7
        def mark(c, coords):
            p=[(x+base+(foot_offset if y>=54 else 0),y+(foot_lift if y>=52 else 0)) for x,y in coords]
            poly(c,p)
        mark(INK,[(27,46),(31,46),(32,50),(31,54),(34,55),(35,57),(33,58),(24,58),
                  (20,57),(19,56),(19,55),(23,54),(26,54),(27,51)])
        mark(FOOT1 if is_near else FOOT0,[(28,49),(30,49),(30,53),(29,54),(32,55),
                   (33,57),(24,57),(22,56),(20,56),(22,55),(26,55),(27,53)])
        mark(FOOT2 if is_near else FOOT1,[(24,55),(27,55),(26,56),(23,56),(22,55)])

    feet(False)
    feet(True)

    # Chest/back outline. Upturned rump feathers remain identifiable in the tilt.
    def b(c,pts):
        poly(c,pts,"torso")
    b(INK,[(19,31),(25,29),(33,30),(39,33),(45,36),(49,37),(53,36),
           (56,33),(58,33),(60,35),(59,38),(55,42),(50,46),(44,49),
           (40,51),(33,53),(26,53),(21,51),(17,47),(15,41),(15,36)])
    b(COAL,[(18,35),(21,32),(27,31),(33,32),(40,35),(45,38),(51,39),
            (56,36),(58,34),(58,36),(55,40),(49,45),(43,48),(38,50),
            (32,51),(26,51),(21,49),(18,45),(17,40)])
    b(BUFF,[(24,39),(30,37),(37,39),(44,40),(49,42),(45,46),(40,48),
            (35,49),(29,49),(23,47),(20,44)])
    b(SILVER,[(29,45),(36,46),(42,45),(46,44),(44,46),(40,48),(35,49),
              (29,49),(25,48),(23,47)])
    b(WINE,[(16,35),(20,32),(25,32),(28,34),(28,38),(26,43),(26,47),
             (23,49),(20,47),(17,44),(16,41)])
    b(CHEST,[(17,36),(20,34),(24,33),(26,35),(26,39),(24,42),(24,45),
              (22,47),(19,45),(18,42),(17,40)])
    b(COPPER,[(18,37),(20,35),(23,34),(24,35),(24,38),(23,40),(21,40),
               (21,42),(20,44),(18,41)])
    # Dark rump with individually stepped curl tips, not a pointy generic bird tail.
    b(DEEP,[(44,36),(48,38),(53,37),(56,34),(57,34),(56,37),(54,39),(57,37),
            (55,41),(51,44),(47,45),(46,42)])
    b(SILVER,[(49,39),(52,39),(54,38),(52,41),(49,42),(47,42),(47,40)])
    # Layered grey scapulars and white-edged cobalt speculum.
    b(DEEP,[(26,33),(31,31),(36,32),(42,35),(47,38),(49,41),(47,44),
            (42,46),(37,46),(32,44),(29,40),(27,37)])
    b(SHALE,[(28,33),(31,32),(36,33),(42,36),(46,39),(46,41),(44,43),
             (39,44),(35,43),(31,40),(29,37)])
    b(SILVER,[(29,34),(32,33),(37,34),(41,36),(42,38),(39,39),(35,39),
              (32,37),(31,36)])
    b(BUFF,[(31,34),(35,34),(39,36),(39,37),(36,37),(33,36)])
    b(CREAM,[(33,39),(38,40),(43,39),(46,38),(47,39),(45,41),(42,42),
             (37,42),(34,41)])
    b(BLUE0,[(33,41),(36,42),(41,42),(45,41),(47,40),(47,43),(44,45),
             (40,45),(37,44)])
    b(BLUE1,[(36,42),(41,42),(45,41),(46,41),(45,43),(41,44),(38,44)])
    b(BLUE2,[(38,42),(41,42),(43,41),(44,42),(42,43),(40,43)])
    b(CREAM,[(39,44),(44,44),(46,43),(47,43),(45,45),(41,46),(38,45)])

    # Full head/neck and broad flat shovel bill; layers follow the neck pivot.
    def h(c,pts):
        poly(c,pts,"head")
    h(INK,[(10,24),(8,22),(9,19),(12,18),(14,14),(17,12),(22,12),(26,14),
           (29,17),(30,22),(29,27),(27,30),(28,35),(26,39),(23,41),(20,39),
           (19,36),(20,31),(18,28),(15,27),(11,27),(8,26),(5,26),(4,24),
           (5,22),(8,22)])
    h(TEAL0,[(11,20),(14,19),(16,15),(19,13),(23,13),(26,15),(28,18),(29,22),
             (28,26),(26,30),(27,35),(25,38),(23,39),(21,37),(21,33),
             (22,30),(19,28),(16,26),(13,25),(11,23)])
    h(TEAL1,[(13,20),(16,18),(17,16),(20,14),(24,14),(27,17),(27,21),
             (26,24),(24,28),(21,30),(19,27),(17,26),(13,24)])
    h(TEAL2,[(15,20),(17,17),(20,15),(23,15),(25,17),(25,19),(23,21),
             (21,23),(19,24),(17,23),(16,22)])
    h(SHEEN,[(18,18),(20,16),(23,16),(24,17),(22,17),(20,18)])
    h(TEAL1,[(22,30),(24,28),(25,28),(24,31),(25,34),(26,36),(24,37),
             (22,35),(22,34)])
    h(CREAM,[(21,34),(23,35),(26,34),(27,35),(26,36),(23,37),(21,36)])
    h(BUFF,[(22,36),(25,36),(26,35),(25,37),(23,38)])
    h(INK,[(15,21),(17,19),(19,19),(21,20),(21,22),(19,23),(17,23),(16,22)])
    dot(CREAM,(17,20))
    h(BILL0,[(5,23),(9,23),(12,21),(15,21),(17,23),(16,25),(13,26),
             (10,26),(8,25),(6,25),(5,24)])
    h(BILL1,[(6,23),(9,23),(12,22),(15,22),(16,23),(15,24),(12,24),
             (9,25),(7,25),(6,24)])
    h(BILL2,[(7,23),(10,23),(12,22),(14,22),(14,23),(11,24),(8,24)])
    dot(WINE,(13,23))
    return pic.resize((TILE,TILE),NN)


def compare(a,b,box):
    x=a.crop(box).tobytes()
    y=b.crop(box).tobytes()
    return sum(x[i:i+4]!=y[i:i+4] for i in range(0,len(x),4))


def connected(alpha):
    low=alpha.resize((GRID,GRID),NN)
    pixels={(x,y) for x in range(GRID) for y in range(GRID) if low.getpixel((x,y))}
    assert pixels
    first=next(iter(pixels))
    todo=deque([first])
    seen={first}
    while todo:
        x,y=todo.popleft()
        for n in ((x-1,y),(x+1,y),(x,y-1),(x,y+1)):
            if n in pixels and n not in seen:
                seen.add(n)
                todo.append(n)
    assert seen==pixels,"detached silhouette"


def validate(clip, frames):
    head=(4,14,60,112)
    feet=(36,114,92,119)
    tail=(84,44,124,102)
    boxes,hshift,fshift,tshift,bill_y=[],[],[],[],[]
    for i,image in enumerate(frames):
        assert image.size==(TILE,TILE)
        assert image.resize((GRID,GRID),NN).resize((TILE,TILE),NN).tobytes()==image.tobytes(),"off-grid pixels"
        a=image.getchannel("A")
        assert set(a.tobytes())=={0,255}
        bb=a.getbbox()
        assert bb[0]>=2 and bb[1]>=8 and bb[2]<=124 and bb[3]<=120,bb
        connected(a)
        boxes.append(bb)
        following=frames[(i+1)%4]
        hshift.append(compare(image,following,head))
        fshift.append(compare(image,following,feet))
        tshift.append(compare(image,following,tail))
        # Track the actual amber bill color, not the whole bounding box.
        bill=[y for y in range(TILE) for x in range(TILE) if image.getpixel((x,y))==(246,207,101,255)]
        assert bill,"missing visible bill highlight"
        bill_y.append(round(sum(bill)/len(bill),2))
        assert bb[3]-1==117,"planted foot line changed"
    assert all(n>30 for n in hshift),hshift
    if clip=="waddle":
        assert all(n>20 for n in fshift),"feet never alternate"
    else:
        assert fshift==[0]*4,"feet slid during the dabble"
        assert all(n>50 for n in tshift),"tail held still during dabble"
        assert bill_y[2]-bill_y[0]>=35,"bill never lowered"
    return {"bounds":boxes,"head_deltas_with_wrap":hshift,"feet_deltas_with_wrap":fshift,
            "tail_deltas_with_wrap":tshift,"mean_bill_highlight_y":bill_y}


def matte(f,scale):
    n=TILE*scale
    pic=Image.new("RGBA",(n,n),"#202937")
    d=ImageDraw.Draw(pic)
    step=8*scale
    for y in range(0,n,step):
        for x in range(0,n,step):
            if (x//step+y//step)%2:
                d.rectangle((x,y,x+step-1,y+step-1),fill="#2c3946")
    pic.alpha_composite(f.resize((n,n),NN))
    return pic.convert("RGB")


def build(out):
    out.mkdir(parents=True,exist_ok=True)
    mallard().save(out/"master.png")
    labels={"waddle":["plant","near step","transfer","far step"],
            "dabble":["rest","lean","bill down","rise"]}
    board=Image.new("RGB",(TILE*4,(TILE+25)*2),"#1b2530")
    receipt={"grid":GRID,"native":TILE,"binary_alpha":True,"silhouette_connected":True,"clips":{}}
    for j,(clip,names) in enumerate(labels.items()):
        frames=[mallard(clip,i) for i in range(4)]
        result=validate(clip,frames)
        atlas=Image.new("RGBA",(TILE*2,TILE*2))
        for i,image in enumerate(frames):
            atlas.paste(image,(i%2*TILE,i//2*TILE))
            x,y=i*TILE,j*(TILE+25)
            ImageDraw.Draw(board).text((x+5,y+6),f"{clip} / {names[i]}",fill=CREAM)
            board.paste(matte(image,1),(x,y+25))
        atlas.save(out/f"{clip}-sheet.png")
        for scale in (1,2):
            views=[matte(image,scale) for image in frames]
            p=out/f"{clip}-{scale}x.gif"
            views[0].save(p,save_all=True,append_images=views[1:],duration=140,loop=0,disposal=2)
            with Image.open(p) as gif:
                assert gif.n_frames==4 and gif.info["loop"]==0
                for k,frame in enumerate(ImageSequence.Iterator(gif)):
                    assert frame.info["duration"]==140
                    assert frame.convert("RGB").tobytes()==views[k].tobytes()
        receipt["clips"][clip]={**result,"frame_ms":140}
    board.resize((board.width*4,board.height*4),NN).save(out/"contact-sheet.png")
    (out/"validation.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(receipt))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out",type=Path)
    build(parser.parse_args().out)
