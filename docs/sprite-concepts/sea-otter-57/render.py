#!/usr/bin/env python3
"""Original DIYPets #57 otter master and motion studies. Output is not a pack."""
import argparse
from collections import deque
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageSequence

DESIGN, TILE = 64, 128
NEAREST = Image.Resampling.NEAREST
INK, DEEP, BARK = "#231c26", "#442d2b", "#664136"
RUST, CLAY, GOLD = "#81533e", "#a56a4a", "#c89161"
DUNE, TAN, MILK = "#e0aa76", "#edbd8c", "#f8d4a4"
LIGHT, NOSE, SHINE = "#ffe7c0", "#30202a", "#fcebcf"
TEAL = "#21323b"


def otter(clip="swim", phase=0):
    """Draw components in the 64px design grid; the head anchor does not bob."""
    img = Image.new("RGBA", (DESIGN, DESIGN))
    draw = ImageDraw.Draw(img)

    def p(c, points):
        draw.polygon(points, fill=c)

    def q(box, c):
        draw.ellipse(box, fill=c)

    def aft(points, travel):
        return [(x, y + round(travel * max(x-46, 0)/12)) for x, y in points]

    if clip == "swim":
        # Rear tip travels down then up. Root shares the pelvis, not the head.
        wave = (0, 5, 0, -5)[phase]
        p(INK, aft([(43,32),(49,33),(55,32),(59,31),(60,33),(60,35),
                    (55,39),(50,41),(46,40),(43,38)], wave))
        p(BARK, aft([(46,34),(51,35),(55,34),(59,33),(58,35),(54,38),
                    (50,39),(46,38)], wave))
        p(CLAY, aft([(48,35),(52,36),(56,35),(57,34),(56,36),(53,37),(49,37)], wave))

        # Far feet disappear behind the hip in recovery, not under the belly.
        rear_states = [
            [(40,36),(45,35),(48,38),(51,42),(50,45),(46,45),(43,42),(40,42)],
            [(40,36),(45,36),(48,39),(47,44),(46,48),(43,49),(41,47),(43,43),(40,41)],
            [(40,35),(45,34),(49,36),(50,39),(48,42),(45,42),(44,40),(40,41)],
            [(40,35),(45,34),(48,33),(51,31),(52,32),(52,35),(48,38),(43,41)],
        ]
        rear = rear_states[phase]
        p(INK, rear)
        for a,b in zip(rear, rear[1:4]):
            draw.line([(a[0]-1,a[1]+1),(b[0]-1,b[1]+1)], fill=RUST)

        # Torso holds a shared root; breathing/motion changes the aft profile 1px.
        tuck = (0, 1, 0, -1)[phase]
        p(INK, [(19,24),(26,22),(33,22),(41,24+tuck),(47,27+tuck),
                (50,32+tuck),(49,36+tuck),(45,40+tuck),(38,43),
                (30,44),(24,42),(20,39),(18,34)])
        p(BARK, [(20,25),(27,24),(34,24),(41,26+tuck),(46,28+tuck),
                 (48,32+tuck),(47,36+tuck),(43,39+tuck),(37,41),
                 (30,42),(24,40),(20,37)])
        p(RUST, [(22,25),(29,24),(36,25),(42,27+tuck),(45,29+tuck),
                 (44,32),(41,33),(37,36),(31,36),(24,34),(21,31)])
        p(CLAY, [(24,26),(30,25),(37,27),(38,28),(35,30),(30,31),
                 (25,30),(22,28)])
        p(DUNE, [(20,33),(25,33),(28,35),(32,36),(36,37),(38,39),
                 (35,41),(30,42),(25,40),(21,37)])
        p(TAN, [(22,35),(28,36),(33,38),(35,39),(32,40),(28,40),(24,39)])
        draw.line([(29,27),(34,27),(38,29),(41,29)], fill=GOLD)
        for n,m in [(32,31),(35,32),(38,30),(42,33),(44,34)]:
            draw.point((n,m), fill=GOLD)

        # Forepaw stroke: reach, power sweep, tuck, sweep back to reach.
        paw = [
            [(24,33),(29,34),(29,38),(27,42),(24,44),(21,43),(19,41),(19,39),(21,38)],
            [(25,34),(29,34),(32,38),(33,43),(31,47),(28,47),(27,45),(28,43),(25,40)],
            [(25,33),(29,34),(32,35),(34,37),(33,40),(30,42),(27,41),(26,38),(23,37)],
            [(23,33),(26,35),(26,39),(24,43),(21,46),(18,46),(17,43),(18,41),(20,40)],
        ]
        p(INK, paw[phase])
        inner = [
            [(24,35),(27,35),(27,38),(25,41),(23,42),(21,41),(21,39)],
            [(26,36),(29,36),(30,39),(31,43),(30,45),(28,45),(29,43),(27,40)],
            [(26,35),(29,35),(32,37),(32,39),(29,40),(28,39),(27,37),(25,37)],
            [(23,36),(24,36),(24,40),(22,43),(20,44),(19,44),(19,42),(21,41)],
        ]
        p(RUST, inner[phase])
        draw.point(((23,42),(30,44),(30,39),(20,43))[phase], fill=GOLD)
    else:
        # Belly-up: chest above the spine. A 1px breathing pulse never shifts the face.
        rise = (0, 1, 2, 1)[phase]
        tip = (0, -2, -3, -1)[phase]
        p(INK, aft([(43,36),(50,37),(55,38),(59,37),(60,38),(59,41),(55,43),
                    (50,43),(45,42),(42,40)], tip))
        p(BARK, aft([(45,38),(50,39),(55,40),(58,38),(58,40),(54,42),(49,42),
                     (45,41)], tip))

        # Far hind flipper breaks the dorsal outline before the nearer heel.
        p(INK, [(39,32),(40,28),(41,24-rise),(44,21-rise),(46,21-rise),
                (46,24-rise),(44,28),(45,33),(42,36)])
        p(BARK, [(41,31),(42,28),(43,24-rise),(45,22-rise),
                 (45,24-rise),(44,27),(43,30),(43,33)])
        p(INK, [(19,25),(24,24),(29,23-rise),(36,23-rise),(42,26),(48,32),
                (50,37),(48,42),(44,45),(37,47),(30,47),(24,45),(20,42),(17,36)])
        p(BARK, [(19,27),(27,25),(34,25-rise),(40,26),(46,32),(48,37),
                 (46,42),(42,45),(36,46),(30,45),(24,43),(20,40)])
        p(RUST, [(21,31),(26,30),(32,29),(39,31),(44,34),(46,38),(43,42),
                 (38,44),(31,44),(26,42),(22,39)])
        p(DUNE, [(20,29),(24,26),(29,24-rise),(35,25-rise),(41,28),(45,33),
                 (43,36),(37,38),(30,39),(23,37),(20,34)])
        p(TAN, [(22,29),(28,26-rise),(34,26-rise),(39,28),(42,32),
                (39,34),(35,35),(29,36),(24,35)])
        p(MILK, [(24,29),(29,26-rise),(35,27-rise),(37,29),(34,32),
                 (28,33),(24,32)])
        draw.line([(34,41),(38,40),(43,37)], fill=GOLD)

        # Both forepaws rest above the chest. Near paw flexes at the wrist.
        p(INK, [(26,30),(28,26-rise),(29,23-rise),(29,21-rise),(31,20-rise),
                (33,22-rise),(33,25-rise),(31,30),(31,32),(29,33)])
        p(CLAY, [(28,29),(30,25-rise),(30,22-rise),(31,21-rise),(32,22-rise),
                 (32,24-rise),(30,28),(30,31),(29,31)])
        p(INK, [(31,35),(34,32),(36,29-rise),(36,25-rise),(38,24-rise),
                (40,24-rise),(41,26-rise),(40,29-rise),(39,33),(37,36),(34,37)])
        p(RUST, [(33,35),(35,32),(37,29-rise),(37,26-rise),(38,25-rise),
                 (40,25-rise),(39,28-rise),(38,32),(36,35),(34,36)])
        draw.point((38,26-rise), fill=GOLD)
        draw.point((31,22-rise), fill=DUNE)
        # Near hind toes rise on the breath without a planted foot lock.
        p(INK, [(42,37),(43,34),(46,31-rise),(48,29-rise),(50,29-rise),
                (51,31-rise),(49,33-rise),(48,38),(45,40)])
        p(RUST, [(44,37),(45,34),(48,31-rise),(50,30-rise),(49,32-rise),
                 (47,37),(45,38)])

    # Shared blunt silver muzzle, cheek, tiny rounded ear. No human clothing.
    q((19,19,27,27), INK)
    q((20,20,26,26), RUST)
    q((21,21,24,24), GOLD)
    p(INK, [(7,27),(9,24),(12,22),(18,22),(22,23),(25,26),(27,29),
            (26,34),(23,38),(18,41),(13,41),(9,39),(6,36),(5,33),(5,29)])
    p(CLAY, [(8,27),(11,24),(16,23),(20,24),(23,26),(25,30),(24,34),
             (22,37),(18,39),(13,39),(9,37),(7,35),(6,31)])
    p(TAN, [(8,27),(12,25),(16,25),(20,27),(22,30),(21,33),(20,36),
            (16,38),(12,38),(9,36),(7,33),(7,30)])
    p(MILK, [(8,28),(12,27),(15,28),(17,29),(18,32),(17,35),(15,37),
             (12,37),(9,35),(7,33),(7,30)])
    p(LIGHT, [(8,31),(10,30),(14,30),(15,32),(13,34),(10,34),(8,33)])
    p(NOSE, [(5,29),(7,27),(9,28),(11,29),(11,31),(9,33),(6,32),(5,31)])
    draw.line([(6,29),(8,29)], fill=GOLD)
    draw.line([(8,33),(9,35),(11,36),(14,36)], fill=RUST)
    for pt in ((10,33),(12,32),(14,33)):
        draw.point(pt, fill=GOLD)
    draw.line([(11,34),(14,33),(16,33)], fill=LIGHT)
    draw.line([(11,35),(14,35),(16,36)], fill=LIGHT)
    if clip == "float":
        draw.line([(15,28),(16,29),(17,30),(18,29),(19,28)], fill=NOSE)
    else:
        q((15,26,19,30), NOSE)
        draw.point((16,27), fill=SHINE)
    draw.line([(21,28),(22,30),(22,32)], fill=DUNE)
    return img.resize((TILE,TILE), NEAREST)


def matte(frame, scale):
    w = TILE * scale
    pic = Image.new("RGBA", (w,w), TEAL)
    d = ImageDraw.Draw(pic)
    step = 8 * scale
    for y in range(0, w, step):
        for x in range(0, w, step):
            if (x//step + y//step) % 2:
                d.rectangle((x,y,x+step-1,y+step-1), fill="#2a4049")
    pic.alpha_composite(frame.resize((w,w), NEAREST))
    return pic.convert("RGB")


def footprint(frame):
    alpha = frame.getchannel("A")
    low = alpha.resize((DESIGN,DESIGN), NEAREST)
    visible = {(x,y) for y in range(DESIGN) for x in range(DESIGN) if low.getpixel((x,y))}
    assert visible
    start = next(iter(visible))
    todo = deque([start])
    seen = {start}
    while todo:
        x,y = todo.popleft()
        for n in ((x-1,y),(x+1,y),(x,y-1),(x,y+1)):
            if n in visible and n not in seen:
                seen.add(n)
                todo.append(n)
    assert seen == visible, "detached or diagonal-only pixel islands"
    return alpha.getbbox()


def change(a,b,region):
    aa = a.crop(region).tobytes()
    bb = b.crop(region).tobytes()
    return sum(aa[i:i+4]!=bb[i:i+4] for i in range(0,len(aa),4))


def validate(clip, frames):
    anchor = (10,44,39,75)
    back = (78,32,122,101)
    limb = (33,34,75,99)
    bbox, aft, stroke, centroid = [], [], [], []
    for i, one in enumerate(frames):
        two = frames[(i+1)%len(frames)]
        assert one.size == (TILE,TILE)
        a = one.getchannel("A")
        assert set(a.tobytes()) == {0,255}
        assert one.resize((DESIGN,DESIGN),NEAREST).resize((TILE,TILE),NEAREST).tobytes()==one.tobytes()
        bounds = footprint(one)
        assert bounds[0] >= 8 and bounds[1] >= 12 and bounds[2] <= 122 and bounds[3] <= 103
        bbox.append(bounds)
        assert change(one,two,anchor) == 0, "fixed head anchor moved"
        aft.append(change(one,two,back))
        stroke.append(change(one,two,limb))
        y = [k for k in range(128) for px in range(128) if a.getpixel((px,k))]
        centroid.append(round(sum(y)/len(y),2))
    assert all(x>=35 for x in aft) and all(x>=24 for x in stroke), (aft,stroke)
    assert max(centroid)-min(centroid) <= 3, centroid
    # The signature float must introduce both restful eyelid and visible belly-up change.
    if clip == "float":
        assert change(frames[0],otter("swim",0),anchor)>=24
    return {"bounds":bbox,"alpha_centroid_y":centroid,
            "aft_changed_pixels_each_step_and_wrap":aft,
            "forelimb_changed_pixels_each_step_and_wrap":stroke}


def build(out):
    out.mkdir(parents=True,exist_ok=True)
    otter().save(out/"master.png")
    receipt = {"design_grid_px":DESIGN,"native_px":TILE,
               "fixed_head_anchor":True,"transparent_silhouette_connected":True,
               "integer_grid_roundtrip":True,"no_ground_baseline_required":True,"loops":{}}
    names = {"swim":["glide","power","tuck","reach"],
             "float":["rest","inhale","crest","exhale"]}
    contact = Image.new("RGB",(TILE*4,(TILE+25)*2),"#182327")
    for row, (clip, labels) in enumerate(names.items()):
        frames = [otter(clip,j) for j in range(4)]
        result = validate(clip,frames)
        atlas = Image.new("RGBA",(TILE*2,TILE*2))
        for i,f in enumerate(frames):
            atlas.paste(f,(i%2*TILE,i//2*TILE))
            x,y = i*TILE, row*(TILE+25)
            ImageDraw.Draw(contact).text((x+5,y+6),f"{clip} / {labels[i]}",fill="#f8d4a4")
            contact.paste(matte(f,1),(x,y+25))
        atlas.save(out/f"{clip}-sheet.png")
        timings = [140]*4
        for scale in (1,2):
            rendered = [matte(f,scale) for f in frames]
            path = out/f"{clip}-{scale}x.gif"
            rendered[0].save(path,save_all=True,append_images=rendered[1:],duration=timings,
                             loop=0,disposal=2)
            with Image.open(path) as gif:
                assert gif.n_frames==4 and gif.info["loop"]==0
                for i,g in enumerate(ImageSequence.Iterator(gif)):
                    assert g.info["duration"]==140
                    assert g.convert("RGB").tobytes()==rendered[i].tobytes()
        result["preview_frame_ms"] = timings
        receipt["loops"][clip] = result
    contact.resize((contact.width*4,contact.height*4),NEAREST).save(out/"contact-sheet.png")
    (out/"validation.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(receipt))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out",type=Path)
    build(parser.parse_args().out)
