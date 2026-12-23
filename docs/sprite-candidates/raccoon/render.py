#!/usr/bin/env python3
"""Original #47 Raccoon master: integer 32-pixel forms, no third-party art."""
import argparse
import hashlib
import json
from pathlib import Path
from PIL import Image, ImageDraw

GROUND = 27
PALETTE = dict(ink="#191e29", dusk="#353747", body="#595567", back="#797383",
               silver="#a29aaa", cream="#e4d6c3", mask="#292735",
               light="#ffeead", gold="#d5954f", food="#754a42")


def frame(snack):
    im = Image.new("RGBA", (32, 32))
    d = ImageDraw.Draw(im)
    p = PALETTE
    # Tail behind the body: three bands and a dark upward tip.
    d.polygon([(19,18),(21,14),(23,12),(24,8),(27,5),(29,5),(30,7),
               (30,12),(28,17),(24,21),(20,22)],fill=p["ink"])
    d.polygon([(21,18),(23,15),(25,12),(25,9),(27,7),(29,7),(29,11),
               (27,16),(24,19),(22,20)],fill=p["silver"])
    d.polygon([(26,8),(27,6),(29,6),(29,8),(27,9)],fill=p["mask"])
    d.polygon([(25,11),(26,10),(29,10),(29,12),(27,13),(25,13)],fill=p["dusk"])
    d.polygon([(23,15),(24,13),(27,14),(28,14),(26,17),(24,17)],fill=p["mask"])
    d.line((22,18,23,19,24,19),fill=p["back"])
    # Far feet and near haunch before the spine; paw rows are fixed.
    d.polygon([(16,21),(21,21),(23,23),(23,26),(22,27),(18,27),
               (17,26),(17,24)],fill=p["ink"])
    d.rectangle((19,24,21,26),fill=p["dusk"])
    d.polygon([(10,20),(14,18),(17,15),(21,15),(24,17),(25,20),(24,23),
               (22,24),(17,24),(15,25),(11,24)],fill=p["ink"])
    d.polygon([(12,20),(15,19),(17,16),(21,16),(23,18),(24,20),(22,23),
               (17,23),(14,24),(12,23)],fill=p["body"])
    d.line((17,17,21,17,22,18),fill=p["back"])
    d.line((13,22,16,23,17,23),fill=p["cream"])
    d.polygon([(16,21),(20,21),(21,22),(21,24),(20,25),(21,26),(20,27),
               (16,27),(15,26),(16,24)],fill=p["ink"])
    d.polygon([(17,22),(19,22),(20,23),(18,25),(18,26),(16,26)],fill=p["back"])
    d.point((18,26),fill=p["silver"])
    # Left-facing head with pointed snout, dark eye mask and cream brow.
    d.polygon([(3,20),(2,18),(4,16),(5,13),(6,10),(7,9),(9,10),
               (10,12),(12,12),(14,10),(16,10),(17,11),(17,15),
               (17,18),(15,21),(13,23),(8,23),(5,21)],fill=p["ink"])
    d.polygon([(7,11),(8,11),(9,13),(7,14)],fill=p["back"])
    d.polygon([(14,12),(16,11),(16,15),(14,14)],fill=p["silver"])
    d.point((15,12),fill=p["cream"])
    d.polygon([(5,16),(7,14),(11,13),(14,14),(16,16),(15,19),
               (13,21),(8,22),(6,21),(4,19)],fill=p["back"])
    d.polygon([(7,15),(9,14),(13,14),(14,15),(11,16),(8,16)],fill=p["cream"])
    d.polygon([(6,17),(9,16),(14,16),(16,17),(15,19),(12,20),(10,19),
               (7,20),(5,19)],fill=p["mask"])
    d.polygon([(4,18),(6,18),(8,19),(10,20),(11,21),(8,22),(6,21),(4,20)],
              fill=p["cream"])
    d.rectangle((3,18,4,19),fill=p["mask"])
    d.point((4,18),fill=p["silver"])
    d.line((6,20,8,21),fill=p["food"])
    if snack:
        d.line((8,17,10,18,11,17),fill=p["light"])
        # Offering pose only: raised near forepaw; hind foot remains rooted.
        d.polygon([(11,21),(13,22),(11,25),(9,25),(7,23),(6,22),
                   (7,21),(9,21),(10,22)],fill=p["ink"])
        d.line((8,22,10,23,11,22),fill=p["silver"])
        d.rectangle((4,21,6,23),fill=p["food"])
        d.line((4,21,5,21,6,22),fill=p["gold"])
        d.point((5,22),fill=p["cream"])
    else:
        d.point((9,17),fill=p["light"])
        d.point((10,17),fill=p["gold"])
        d.polygon([(10,22),(13,22),(13,24),(12,25),(12,27),(8,27),
                   (7,26),(9,24)],fill=p["ink"])
        d.line((11,23,10,25,9,26),fill=p["silver"])
    return im


def build(out):
    out.mkdir(parents=True, exist_ok=True)
    sprites = [frame(False), frame(True)]
    master, pose = sprites
    plate = Image.new("RGB", (256, 149), "#20242f")
    d = ImageDraw.Draw(plate)
    for i, name in enumerate(("idle master", "snack offering")):
        src = sprites[i]
        a = src.getchannel("A")
        assert a.getbbox()[3] == GROUND+1
        assert all(a.getpixel(pos)==0 for pos in ((0,0),(31,0),(0,31),(31,31)))
        assert {i for i, n in enumerate(a.histogram()) if n} == {0,255}
        sprite = src.resize((128,128), Image.Resampling.NEAREST)
        assert sprite.resize((32,32), Image.Resampling.NEAREST).tobytes()==src.tobytes()
        sprite.save(out/("master-128.png" if i==0 else "snack-128.png"))
        plate.paste(sprite, (128*i,0), sprite)
        d.text((128*i+16,131), name, fill="#e4d6c3")
    # Test the specified planted hind-foot area; only a face/foreleg gesture.
    assert master.crop((16,24,21,28)).tobytes()==pose.crop((16,24,21,28)).tobytes()
    diffs=[(x,y) for y in range(32) for x in range(32) if master.getpixel((x,y))!=pose.getpixel((x,y))]
    assert 0 < len(diffs) <= 60 and all(4 <= x <= 13 and 17 <= y <= 27 for x,y in diffs)
    master.save(out/"master-32.png")
    plate.save(out/"poses.png")
    receipt={
        "issue":47, "status":"unapproved-master-and-one-pose", "ground_row":GROUND,
        "gesture_pixel_diff":len(diffs), "master_pixel_sha256":hashlib.sha256(master.tobytes()).hexdigest(),
        "snack_pixel_sha256":hashlib.sha256(pose.tobytes()).hexdigest(),
    }
    (out/"receipt.json").write_text(json.dumps(receipt, indent=2)+"\n", encoding="utf-8")
    print(json.dumps(receipt))


if __name__ == "__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("out", type=Path)
    build(cli.parse_args().out)
