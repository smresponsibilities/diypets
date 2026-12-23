#!/usr/bin/env python3
"""Original Cockatiel #61 pixel source and review exports, not a runtime pack."""
import argparse
from collections import deque
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageSequence

GRID, TILE = 64, 128
NN = Image.Resampling.NEAREST
INK, DARK, SLATE = "#211e2a", "#373340", "#575363"
ASH, LINT, WHITE = "#767585", "#aaa8ad", "#ebe2d0"
GOLD, SUN, LEMON = "#d7a643", "#f5d365", "#ffe89b"
OCHRE, CHEEK, HEAT = "#ae7837", "#db683c", "#f68b46"
PUPIL, GLINT, TALON = "#28212c", "#fff0b8", "#a38584"


def bird(clip="perch", phase=0):
    """Shared master layers; motion moves joints, not per-frame centering."""
    img = Image.new("RGBA", (GRID, GRID))
    d = ImageDraw.Draw(img)
    lift = (0, 0, -5, 0)[phase] if clip == "hop" else 0
    nod = (0, 1, -1, 1)[phase] if clip == "perch" else ((0, 0, -1, 0)[phase] if clip == "talk" else (0, 1, -2, 1)[phase])
    crest = {"perch": (2, 1, 0, 1), "talk": (2, 2, 3, 2), "hop": (2, 3, 0, 3)}[clip][phase]
    lean = (0, -1, -1, 0)[phase] if clip == "hop" else 0
    hop = phase if clip == "hop" else 0

    def poly(color, pts, *, head=False, plume=False):
        d.polygon([(x + (lean if head else 0),
                    y + lift + (nod if head else 0) +
                    ((crest if y <= 10 else crest//2) + (max(0,14-y)*3//4 if hop==2 else 0) if plume else 0))
                    for x,y in pts], fill=color)

    # Distant wing and upright feather fan during the takeoff; tucked otherwise.
    if hop == 2:
        poly(INK, [(31,29),(35,24),(37,17),(40,11),(43,10),(44,11),(44,15),
                   (45,21),(44,23),(45,25),(42,29),(42,32),(37,36)])
        poly(SLATE, [(33,29),(37,24),(38,18),(41,12),(43,11),(43,16),
                     (44,21),(43,24),(44,25),(41,29),(37,34)])
        poly(LINT, [(38,20),(40,16),(41,14),(42,15),(41,20),(41,23),(38,27)])
        poly(ASH, [(41,24),(43,23),(43,25),(41,28),(39,29),(40,26)])

    # Long pointed tail behind the belly. Silhouette is clearly not an owl.
    bend = (0, -1, 1, -1)[hop]
    poly(INK, [(34,38),(41,39),(46,46),(51,51+bend),(57,54+bend),
               (57,56+bend),(53,56+bend),(52,58+bend),(48,57+bend),
               (44,54+bend),(40,50),(36,47)])
    poly(DARK, [(36,40),(40,41),(45,47),(50,52+bend),(55,54+bend),
                (56,55+bend),(52,55+bend),(52,56+bend),(49,56+bend),
                (45,53+bend),(41,49),(37,46)])
    poly(ASH, [(39,43),(43,46),(47,51+bend),(53,54+bend),(51,54+bend),
               (48,53+bend),(42,49)])
    poly(LINT, [(46,50+bend),(49,52+bend),(52,53+bend),
                (53,54+bend),(49,53+bend)])

    # Legs and visible separate toe hooks; takeoff tucks them away from the rail.
    if hop == 2:
        poly(INK, [(26,47),(28,47),(28,51),(30,53),(29,56),(25,55),
                   (24,53),(26,51)])
        poly(TALON, [(26,51),(27,50),(27,52),(29,53),(28,54),(26,54),(25,53)])
        poly(INK, [(31,47),(34,47),(34,50),(36,52),(35,54),(32,54),
                   (31,52),(32,50)])
        poly(SLATE, [(32,51),(33,51),(35,52),(34,53),(32,53)])
    else:
        p = [(31,50),(34,50),(34,55),(38,56),(38,58),(27,58),(27,56),(30,54)]
        poly(INK,p)
        poly(SLATE, [(31,54),(33,53),(33,55),(37,56),(36,57),(28,57)])
        poly(INK,[(24,50),(27,50),(27,55),(31,56),(31,58),(20,58),
                  (18,57),(17,57),(17,56),(20,54),(24,54)])
        poly(TALON,[(24,53),(26,53),(26,55),(29,56),(27,57),(21,57),
                    (20,56),(18,56),(20,55),(24,55)])
        poly(LINT,[(22,55),(23,55),(22,56),(21,56)])

    # Grey torso and the long white shoulder bar. Body footprint stays on its root.
    bow = 2 if hop in (1, 3) else 0
    poly(INK, [(22,26+bow),(32,24+bow),(39,27),(43,32),(44,40),
               (41,47),(34,52),(27,53),(22,50),(19,45),(17,38),(18,31)])
    poly(SLATE, [(22,27+bow),(31,26+bow),(37,28),(41,32),(42,40),
                 (39,46),(34,50),(27,51),(22,48),(19,42),(19,33)])
    poly(ASH, [(20,32),(24,27+bow),(31,28),(34,32),(34,36),(31,40),
               (30,46),(27,50),(23,47),(20,42)])
    poly(LINT, [(21,33),(24,31),(27,32),(27,36),(25,39),(25,42),(23,44),
                (21,42),(20,38)])
    poly(DARK, [(34,44),(38,40),(41,40),(40,44),(36,48),(32,50),(29,50)])
    if hop == 2:
        # Leading wing lifted; articulated primaries fan instead of mirroring the tail.
        poly(INK, [(30,32),(34,26),(38,24),(44,24),(52,21),(59,18),(60,19),
                   (59,22),(56,26),(58,26),(57,28),(52,32),(52,34),(45,37),
                   (39,37),(34,38),(31,36)])
        poly(ASH, [(31,33),(35,28),(39,26),(45,26),(52,23),(58,20),
                   (57,23),(52,27),(56,27),(53,29),(50,31),(51,33),
                   (46,35),(39,36),(34,37)])
        poly(SLATE, [(33,34),(39,32),(43,30),(48,28),(52,27),(49,31),(46,33),
                     (42,34),(39,35)])
        poly(WHITE, [(35,28),(39,26),(44,26),(48,24),(50,24),(47,27),
                     (44,29),(40,30),(38,32),(34,32)])
        poly(LINT, [(46,29),(50,27),(52,26),(51,28),(48,30),(46,31)])
    elif hop in (1,3):
        aft = 1 if hop == 1 else 3
        poly(INK, [(29,31),(32,28),(39,29),(42,32),(44,37),(47+aft,41),
                   (49+aft,44),(47+aft,46),(43+aft,46),(39,43),(35,43),
                   (30,39),(29,36)])
        poly(SLATE, [(30,33),(33,30),(38,31),(41,34),(43,38),(47+aft,42),
                     (48+aft,44),(45+aft,44),(41,43),(38,41),(34,41),(31,38)])
        poly(WHITE, [(32,32),(36,31),(39,33),(41,36),(44,38),(45,40),
                     (42,40),(38,38),(34,38),(32,36)])
        poly(ASH, [(36,39),(41,40),(44,42),(47+aft,43),(45+aft,44),(41,43),(38,42)])
    else:
        poly(INK, [(28,30),(33,28),(39,29),(42,32),(43,38),(42,42),
                   (40,45),(36,47),(33,45),(31,41),(29,37)])
        poly(ASH, [(29,31),(33,30),(38,31),(41,34),(42,38),(41,41),
                   (39,44),(36,45),(34,44),(32,40),(30,36)])
        poly(WHITE, [(31,32),(35,31),(38,32),(39,34),(39,37),(37,40),
                     (35,40),(32,37),(31,35)])
        poly(SLATE, [(35,42),(38,41),(40,38),(41,38),(40,42),
                    (38,44),(36,44)])

    # Backward-swept, three-tip crest. Does not share the owl's tuft shape.
    poly(INK, [(20,21),(18,15),(18,10),(20,4),(22,2),(24,2),(24,5),
               (24,8),(26,9),(28,6),(32,5),(34,6),(33,8),(30,10),
               (28,14),(31,13),(36,13),(37,14),(35,16),(30,18),(28,21)], head=True, plume=True)
    poly(GOLD, [(21,19),(19,15),(19,11),(21,6),(23,3),(23,7),(22,11),
                (22,14),(25,12),(28,9),(31,7),(32,7),(29,10),(28,14),
                (27,16),(31,15),(35,14),(34,16),(29,18),(27,20)], head=True, plume=True)
    poly(SUN, [(20,14),(20,10),(22,6),(22,9),(21,12),(21,15),
               (23,15),(27,12),(26,15),(24,17),(22,17)], head=True, plume=True)

    # Pale broad face, one visible eye and the orange cheek patch.
    poly(INK, [(12,22),(15,18),(20,17),(25,17),(29,20),(31,24),
               (30,29),(27,34),(23,35),(19,33),(16,30),(12,27)], head=True)
    poly(GOLD, [(13,23),(16,19),(20,18),(24,18),(28,20),(29,24),
                (28,28),(25,32),(23,33),(19,32),(16,28),(13,26)], head=True)
    poly(SUN, [(14,22),(17,20),(21,19),(24,20),(27,22),(27,26),
               (25,29),(21,30),(18,28),(15,26)], head=True)
    poly(LEMON, [(14,23),(17,21),(22,20),(24,21),(25,23),(23,25),
                 (21,26),(18,26),(16,25)], head=True)
    poly(CHEEK, [(19,26),(21,25),(24,25),(26,27),(25,30),(23,31),
                 (20,30),(19,29)], head=True)
    poly(HEAT, [(21,26),(23,26),(24,27),(24,28),(22,29),(21,28)], head=True)
    cx,cy = lean, lift+nod
    if clip == "perch" and phase == 1:
        d.line([(16+cx,23+cy),(18+cx,24+cy),(20+cx,23+cy)], fill=PUPIL)
    else:
        d.ellipse((16+cx,21+cy,20+cx,25+cy), fill=PUPIL)
        d.point((17+cx,22+cy), fill=GLINT)

    # Hooked upper bill stays in place on the face; lower bill articulates.
    jaw = (0, 2, 4, 1)[phase] if clip == "talk" else 0
    poly(INK, [(10,23),(14,22),(17,24),(17,27+jaw),(15,29+jaw),
               (12,28+jaw),(12,26),(10,27),(8,27),(8,25)], head=True)
    if jaw:
        poly(OCHRE, [(11,26),(15,26),(15,27+jaw),(13,27+jaw)], head=True)
        poly(LINT, [(12,27+jaw),(14,27+jaw),(15,26+jaw),(15,28+jaw),
                    (13,28+jaw)], head=True)
    else:
        poly(SLATE, [(12,26),(15,26),(16,27),(14,28),(12,27)], head=True)
    poly(LINT, [(10,24),(14,23),(16,24),(15,25),(12,25),(10,26),(9,26)], head=True)
    d.point((10+cx,24+cy), fill=WHITE)
    return img.resize((TILE,TILE),NN)


def difference(first, second, box):
    a = first.crop(box).tobytes()
    b = second.crop(box).tobytes()
    return sum(a[i:i+4] != b[i:i+4] for i in range(0,len(a),4))


def connected(alpha):
    small = alpha.resize((GRID,GRID),NN)
    lit = {(x,y) for y in range(GRID) for x in range(GRID) if small.getpixel((x,y))}
    start = next(iter(lit))
    done = {start}
    todo = deque([start])
    while todo:
        x,y = todo.popleft()
        for near in ((x-1,y),(x+1,y),(x,y-1),(x,y+1)):
            if near in lit and near not in done:
                done.add(near)
                todo.append(near)
    assert done == lit, "detached pixels"


def validate(clip, frames):
    whole = (0,0,128,128)
    feet = (32,100,78,121)
    wings = (58,28,119,82)
    mouth = (14,43,35,66)
    bottoms, widths, edits, wing_edits, mouth_edits = [], [], [], [], []
    for i, frame in enumerate(frames):
        a = frame.getchannel("A")
        assert frame.size == (TILE,TILE)
        assert set(a.tobytes()) == {0,255}
        assert frame.resize((GRID,GRID),NN).resize((TILE,TILE),NN).tobytes() == frame.tobytes(), "off-grid pixels"
        bounds = a.getbbox()
        assert bounds[0] >= 12 and bounds[2] <= 122 and bounds[1] > 0 and bounds[3] <= 120, bounds
        connected(a)
        bottoms.append(bounds[3]-1)
        widths.append(bounds[2]-bounds[0])
        nxt = frames[(i+1)%4]
        edits.append(difference(frame,nxt,whole))
        wing_edits.append(difference(frame,nxt,wings))
        mouth_edits.append(difference(frame,nxt,mouth))
        if clip != "hop":
            assert difference(frame, frames[0], feet) == 0, "perch feet moved"
    assert all(n > 12 for n in edits), edits
    if clip == "hop":
        assert bottoms[0] == bottoms[1] == bottoms[3] == 117
        assert bottoms[2] <= bottoms[0]-8, "hop did not leave the rail"
        assert all(n >= 100 for n in wing_edits), wing_edits
        assert widths[2] > widths[0]
    elif clip == "talk":
        assert bottoms == [117]*4 and all(n >= 12 for n in mouth_edits)
    else:
        assert bottoms == [117]*4
    return {"lowest_opaque_rows":bottoms,"sprite_widths":widths,
            "changed_pixels_each_step_and_wrap":edits,
            "wing_changed_pixels_each_step_and_wrap":wing_edits,
            "beak_changed_pixels_each_step_and_wrap":mouth_edits}


def matte(frame, scale):
    size = TILE*scale
    pic=Image.new("RGBA",(size,size),"#25252e")
    d=ImageDraw.Draw(pic)
    step=8*scale
    for y in range(0,size,step):
        for x in range(0,size,step):
            if (x//step+y//step)%2:
                d.rectangle((x,y,x+step-1,y+step-1),fill="#363544")
    pic.alpha_composite(frame.resize((size,size),NN))
    return pic.convert("RGB")


def build(output):
    output.mkdir(parents=True,exist_ok=True)
    bird().save(output/"master.png")
    names={"perch":["rest","blink","crest lift","settle"],
           "hop":["rest","load","wing push","land"],
           "talk":["closed","open","wide","close"]}
    contact=Image.new("RGB",(TILE*4,(TILE+25)*3),"#1f202a")
    report={"design_grid":GRID,"native_tile":TILE,"two_value_alpha":True,
            "integer_grid_roundtrip":True,"silhouette_four_connected":True,"clips":{}}
    for row,(clip,labels) in enumerate(names.items()):
        frames=[bird(clip,i) for i in range(4)]
        result=validate(clip,frames)
        atlas=Image.new("RGBA",(TILE*2,TILE*2))
        for i,f in enumerate(frames):
            atlas.paste(f,(i%2*TILE,i//2*TILE))
            x,y=i*TILE,row*(TILE+25)
            ImageDraw.Draw(contact).text((x+5,y+6),f"{clip} / {labels[i]}",fill=LEMON)
            contact.paste(matte(f,1),(x,y+25))
        atlas.save(output/f"{clip}-sheet.png")
        for scale in (1,2):
            views=[matte(f,scale) for f in frames]
            path=output/f"{clip}-{scale}x.gif"
            views[0].save(path,save_all=True,append_images=views[1:],duration=140,loop=0,disposal=2)
            with Image.open(path) as gif:
                assert gif.n_frames==4 and gif.info["loop"]==0
                for i,frame in enumerate(ImageSequence.Iterator(gif)):
                    assert frame.info["duration"]==140
                    assert frame.convert("RGB").tobytes()==views[i].tobytes()
        report["clips"][clip]={**result,"frame_ms":140}
    contact.resize((contact.width*4,contact.height*4),NN).save(output/"contact-sheet.png")
    (output/"validation.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(report))


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out",type=Path)
    build(parser.parse_args().out)
