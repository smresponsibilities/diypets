#!/usr/bin/env python3
"""Pixel-locked #54 master and expression studies, not an approved pet."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from PIL import Image, ImageDraw

NATIVE = 32
GROUND = 28
COLOURS = {
    "ink": "#16212d", "seam": "#334857", "steel": "#526c7d",
    "sky": "#809cab", "ivory": "#e6e2d0", "white": "#f5edda",
    "screen": "#19343e", "panel": "#235060", "vane": "#bf672d",
    "gold": "#f1ab48", "glint": "#ffe092", "mint": "#88dbc5",
    "fluor": "#f4f4cb", "red": "#ff9478",
}
NAMES = ("thinking", "build-passed", "tests-failed", "token-burst")


def draw(state):
    im = Image.new("RGBA", (32, 32))
    d = ImageDraw.Draw(im)
    c = COLOURS
    # Far foot and hip first; the same leg geometry anchors all four badges.
    d.polygon([(17, 23), (22, 23), (22, 25), (24, 26), (24, 28),
               (17, 28), (16, 27), (16, 25)], fill=c["ink"])
    d.rectangle((18, 25, 22, 27), fill=c["seam"])
    d.line((18, 27, 22, 27), fill=c["steel"])
    # Housing with offset face plate; viewpoint is 3/4 facing left.
    d.polygon([(9, 8), (15, 5), (24, 5), (27, 7), (28, 10), (28, 20),
               (25, 24), (16, 25), (10, 23), (6, 20), (5, 11)],
              fill=c["ink"])
    d.polygon([(10, 9), (15, 7), (24, 7), (26, 9), (26, 19), (24, 22),
               (16, 23), (10, 21), (7, 19), (7, 12)], fill=c["steel"])
    d.polygon([(8, 12), (10, 9), (15, 8), (19, 9), (21, 12), (21, 19),
               (19, 21), (11, 21), (8, 19)], fill=c["ivory"])
    d.line((11, 9, 15, 8, 19, 9), fill=c["white"])
    d.polygon([(9, 12), (11, 11), (17, 11), (19, 13), (19, 18),
               (18, 19), (11, 19), (9, 18)], fill=c["screen"])
    d.line((10, 18, 17, 18), fill=c["panel"])
    d.line((20, 7, 23, 7, 25, 9), fill=c["sky"])
    d.rectangle((22, 12, 25, 17), fill=c["seam"])
    d.rectangle((23, 13, 24, 16), fill=c["vane"])
    d.point((23, 13), fill=c["gold"])
    # Copper antenna and side vent are silhouette and tactile cues.
    d.line((21, 6, 21, 2, 22, 1, 24, 1), fill=c["ink"], width=2)
    d.line((22, 5, 22, 2, 24, 2), fill=c["vane"])
    d.point((24, 2), fill=c["glint"])
    d.line((22, 19, 24, 19, 24, 20), fill=c["seam"])
    # Near foot and gait pivot overlap the shell.
    d.polygon([(11, 22), (16, 22), (17, 24), (16, 26), (17, 27),
               (16, 28), (9, 28), (8, 27), (8, 26), (10, 25)], fill=c["ink"])
    d.polygon([(11, 23), (15, 23), (15, 25), (13, 26), (13, 27),
               (9, 27), (9, 26), (11, 25)], fill=c["sky"])
    d.point((12, 24), fill=c["ivory"])
    d.line((10, 27, 15, 27), fill=c["seam"])
    # Shape-first 9×7 status screen. Hue is secondary, never the only cue.
    if state == "thinking":
        d.line((11, 14, 12, 14, 12, 15), fill=c["mint"])
        d.line((16, 14, 17, 14, 17, 15), fill=c["mint"])
        d.point((11, 14), fill=c["fluor"])
        d.point((16, 14), fill=c["fluor"])
        d.point((14, 17), fill=c["gold"])
    elif state == "build-passed":
        d.line((11, 15, 13, 17, 17, 13), fill=c["mint"], width=1)
        d.line((12, 15, 13, 16, 16, 13), fill=c["fluor"])
    elif state == "tests-failed":
        d.line((12, 13, 16, 17), fill=c["red"])
        d.line((16, 13, 12, 17), fill=c["red"])
        d.point((14, 15), fill=c["fluor"])
    elif state == "token-burst":
        d.line((15, 12, 12, 15, 15, 15, 13, 17), fill=c["glint"])
        d.point((17, 13), fill=c["gold"])
        d.point((17, 17), fill=c["gold"])
    else:
        raise ValueError(state)
    return im


def preview_svg(im, out):
    # Native 32 px aligned rectangles; no subpixel transforms or filters.
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128" width="128" height="128" shape-rendering="crispEdges">']
    for group in ["body", "antenna", "face"]:
        parts.append(f'<g id="{group}">')
        for y in range(NATIVE):
            for x in range(NATIVE):
                if group != ("antenna" if y < 7 else "face" if 9 <= x <= 19 and 11 <= y <= 19 else "body"):
                    continue
                r,g,b,a = im.getpixel((x,y))
                if a:
                    parts.append(f'<rect x="{4*x}" y="{4*y}" width="4" height="4" fill="#{r:02x}{g:02x}{b:02x}"/>')
        parts.append('</g>')
    parts.append("</svg>")
    out.write_text("\n".join(parts)+"\n",encoding="utf-8")


def build(out):
    out.mkdir(parents=True, exist_ok=True)
    review = Image.new("RGB", (256, 294), "#1c2731")
    labels = ImageDraw.Draw(review)
    images = [draw(state) for state in NAMES]
    alpha = images[0].getchannel("A")
    assert alpha.getbbox() == (5, 1, 29, GROUND+1)
    differences = []
    for i, im in enumerate(images):
        assert im.getchannel("A").tobytes() == alpha.tobytes()
        changes = [(x,y) for y in range(NATIVE) for x in range(NATIVE)
                   if im.getpixel((x,y)) != images[0].getpixel((x,y))]
        assert all(9 <= x <= 19 and 11 <= y <= 19 for x,y in changes)
        differences.append(len(changes))
        px = im.resize((128,128), Image.Resampling.NEAREST)
        assert px.resize((32,32), Image.Resampling.NEAREST).tobytes() == im.tobytes()
        assert set(im.getchannel("A").getdata()) == {0,255}
        x,y = 128*(i%2),147*(i//2)
        review.paste(px,(x,y),px)
        labels.text((x+16,y+129),NAMES[i],fill="#e6e2d0")
    images[0].save(out/"master-32.png")
    images[0].resize((128,128),Image.Resampling.NEAREST).save(out/"master-128.png")
    preview_svg(images[0],out/"master.svg")
    review.save(out/"expressions.png")
    receipt = {
        "issue":54, "status":"unapproved-master-study", "algorithm":"hand-placed integer pixel polygons",
        "native_dimensions":[32,32], "ground_row":GROUND, "outline_alpha":[0,255],
        "states":list(NAMES), "face_only_diff_pixels":differences,
        "master_pixel_sha256":sha256(images[0].tobytes()).hexdigest(),
    }
    (out/"receipt.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(receipt))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("out", type=Path)
    build(cli.parse_args().out)
