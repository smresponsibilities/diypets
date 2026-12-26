#!/usr/bin/env python3
"""Generate original Scribblenauts-inspired object reference rasters for tracing.

Style cues taken from Scribblenauts' object library: bold dark outlines, flat
saturated fills, simple readable silhouettes that stay legible at small sizes.
Every shape here is original procedural geometry (no external art), licensed
CC0-1.0, and is only a candidate reference input for Unlimited-SVG tracing.

Usage:
  python3 tools/art-trace/scribble_objects.py --out art-sources/objects --count 120
"""
import argparse
import json
import math
import random
from pathlib import Path

from PIL import Image, ImageDraw

OUTLINE = (28, 24, 32)
SIZE = 512
STROKE = 12

PALETTE = [
    (232, 97, 60), (245, 178, 66), (88, 184, 245), (107, 196, 122),
    (155, 110, 214), (232, 120, 170), (240, 226, 196), (140, 150, 165),
    (96, 66, 48), (68, 160, 160), (255, 214, 102), (196, 86, 86),
]


def draw_shapes(draw, shapes):
    """Shapes are (kind, geometry, fill) tuples; every shape gets a dark outline."""
    for shape in shapes:
        kind = shape[0]
        if kind == "ellipse":
            _, box, fill = shape
            draw.ellipse(box, fill=fill, outline=OUTLINE, width=STROKE)
        elif kind == "rect":
            _, box, fill = shape
            draw.rounded_rectangle(box, radius=18, fill=fill, outline=OUTLINE, width=STROKE)
        elif kind == "poly":
            _, pts, fill = shape
            draw.polygon(pts, fill=fill, outline=OUTLINE, width=STROKE)
        elif kind == "line":
            _, pts, fill, width = shape
            draw.line(pts, fill=OUTLINE, width=width + STROKE, joint="curve")
            draw.line(pts, fill=fill, width=width, joint="curve")
        elif kind == "arc":
            _, box, start, end, fill, width = shape
            draw.arc(box, start, end, fill=OUTLINE, width=width + STROKE)
            draw.arc(box, start, end, fill=fill, width=width)


def eyes(cx, cy, gap=34, r=13):
    return [
        ("ellipse", (cx - gap - r, cy - r, cx - gap + r, cy + r), OUTLINE),
        ("ellipse", (cx + gap - r, cy - r, cx + gap + r, cy + r), OUTLINE),
        ("ellipse", (cx - gap - 4, cy - 6, cx - gap + 4, cy + 4), (255, 255, 255)),
        ("ellipse", (cx + gap - 4, cy - 6, cx + gap + 4, cy + 4), (255, 255, 255)),
    ]


def creature(body, accent, *, wings=False, horns=False, ears="round", tail=True,
             legs=True, beak=False, shell=False, long_neck=False, spikes=False, teeth=False):
    shapes = []
    # body
    shapes.append(("ellipse", (120, 220, 392, 430), body))
    # legs
    if legs:
        shapes.append(("rect", (160, 390, 220, 470), accent))
        shapes.append(("rect", (292, 390, 352, 470), accent))
    # tail
    if tail:
        shapes.append(("line", [(380, 330), (450, 290), (470, 340)], accent, 26))
    # neck + head
    if long_neck:
        shapes.append(("line", [(300, 250), (330, 140)], body, 44))
        head_cy = 120
    else:
        head_cy = 150
    head_cx = 250
    if shell:
        shapes.append(("ellipse", (100, 250, 410, 420), accent))
    if spikes:
        for i in range(4):
            x = 170 + i * 56
            shapes.append(("poly", [(x, 235), (x + 28, 180), (x + 56, 235)], accent))
    if wings:
        shapes.append(("poly", [(150, 270), (30, 190), (90, 330)], accent))
        shapes.append(("poly", [(350, 270), (470, 190), (410, 330)], accent))
    shapes.append(("ellipse", (head_cx - 90, head_cy - 80, head_cx + 90, head_cy + 80), body))
    if horns:
        shapes.append(("poly", [(head_cx - 70, head_cy - 60), (head_cx - 84, head_cy - 128), (head_cx - 34, head_cy - 74)], accent))
        shapes.append(("poly", [(head_cx + 70, head_cy - 60), (head_cx + 84, head_cy - 128), (head_cx + 34, head_cy - 74)], accent))
    if ears == "round":
        shapes.append(("ellipse", (head_cx - 108, head_cy - 82, head_cx - 52, head_cy - 20), body))
        shapes.append(("ellipse", (head_cx + 52, head_cy - 82, head_cx + 108, head_cy - 20), body))
    elif ears == "pointy":
        shapes.append(("poly", [(head_cx - 80, head_cy - 54), (head_cx - 72, head_cy - 130), (head_cx - 24, head_cy - 72)], body))
        shapes.append(("poly", [(head_cx + 80, head_cy - 54), (head_cx + 72, head_cy - 130), (head_cx + 24, head_cy - 72)], accent))
    elif ears == "long":
        shapes.append(("ellipse", (head_cx - 80, head_cy - 168, head_cx - 38, head_cy - 30), body))
        shapes.append(("ellipse", (head_cx + 38, head_cy - 168, head_cx + 80, head_cy - 30), accent))
    shapes.extend(eyes(head_cx, head_cy - 6))
    if beak:
        shapes.append(("poly", [(head_cx - 26, head_cy + 22), (head_cx, head_cy + 70), (head_cx + 26, head_cy + 22)], accent))
    else:
        shapes.append(("line", [(head_cx - 22, head_cy + 40), (head_cx + 22, head_cy + 40)], OUTLINE, 8))
    if teeth:
        for x in (head_cx - 26, head_cx + 6):
            shapes.append(("poly", [(x, head_cy + 36), (x + 8, head_cy + 64), (x + 16, head_cy + 36)], (250, 250, 246)))
    return shapes


def object_shape(kind, main, accent, variant=0):
    """Scribblenauts-style everyday objects: a few readable parametric archetypes."""
    shapes = []
    if kind == "apple":
        shapes.append(("ellipse", (130, 190, 382, 430), main))
        shapes.append(("rect", (236, 120, 276, 210), accent))
        shapes.append(("poly", [(270, 170), (360, 130), (330, 205)], (107, 196, 122)))
    elif kind == "book":
        shapes.append(("poly", [(110, 150), (256, 180), (256, 430), (110, 400)], main))
        shapes.append(("poly", [(402, 150), (256, 180), (256, 430), (402, 400)], accent))
        shapes.append(("line", [(180, 220), (220, 230)], (245, 240, 220), 10))
        shapes.append(("line", [(180, 270), (220, 280)], (245, 240, 220), 10))
    elif kind == "sword":
        shapes.append(("rect", (156, 70, 356, 330), main))
        shapes.append(("rect", (102, 300, 410, 350), accent))
        shapes.append(("rect", (226, 350, 286, 470), (96, 66, 48)))
        shapes.append(("ellipse", (206, 430, 306, 490), accent))
    elif kind == "shield":
        shapes.append(("poly", [(110, 120), (402, 120), (402, 300), (256, 450), (110, 300)], main))
        shapes.append(("poly", [(160, 175), (352, 175), (352, 290), (256, 380), (160, 290)], accent))
    elif kind == "key":
        shapes.append(("ellipse", (90, 150, 250, 310), main))
        shapes.append(("ellipse", (140, 200, 200, 260), (245, 247, 251)))
        shapes.append(("rect", (220, 300, 420, 355), main))
        shapes.append(("rect", (350, 340, 400, 430), main))
    elif kind == "house":
        shapes.append(("poly", [(256, 60), (460, 240), (52, 240)], main))
        shapes.append(("rect", (130, 240, 382, 440), accent))
        shapes.append(("rect", (220, 320, 292, 440), (96, 66, 48)))
        shapes.append(("rect", (160, 280, 210, 330), (160, 220, 245)))
    elif kind == "car":
        shapes.append(("rect", (60, 280, 452, 390), main))
        shapes.append(("poly", [(130, 280), (170, 180), (340, 180), (390, 280)], accent))
        shapes.append(("ellipse", (110, 340, 200, 430), OUTLINE))
        shapes.append(("ellipse", (310, 340, 400, 430), OUTLINE))
    elif kind == "boat":
        shapes.append(("poly", [(70, 320), (442, 320), (380, 430), (130, 430)], main))
        shapes.append(("rect", (244, 110, 268, 330), (96, 66, 48)))
        shapes.append(("poly", [(268, 130), (390, 300), (268, 300)], accent))
    elif kind == "tree":
        shapes.append(("rect", (228, 280, 284, 450), (96, 66, 48)))
        shapes.append(("ellipse", (100, 80, 412, 340), main))
        shapes.append(("ellipse", (150, 140, 270, 250), accent))
    elif kind == "cloud":
        shapes.append(("ellipse", (100, 220, 290, 380), main))
        shapes.append(("ellipse", (200, 150, 410, 360), main))
        shapes.append(("ellipse", (300, 230, 440, 370), accent))
    elif kind == "star":
        pts = []
        for i in range(10):
            a = -math.pi / 2 + i * math.pi / 5
            r = 190 if i % 2 == 0 else 82
            pts.append((256 + r * math.cos(a), 256 + r * math.sin(a)))
        shapes.append(("poly", pts, main))
    elif kind == "mushroom":
        shapes.append(("rect", (210, 280, 302, 450), accent))
        shapes.append(("ellipse", (100, 120, 412, 330), main))
        shapes.append(("ellipse", (160, 180, 220, 230), (245, 240, 220)))
        shapes.append(("ellipse", (310, 200, 370, 250), (245, 240, 220)))
    elif kind == "crown":
        shapes.append(("poly", [(90, 380), (70, 170), (180, 290), (256, 130), (332, 290), (442, 170), (422, 380)], main))
        shapes.append(("rect", (90, 360, 422, 430), accent))
        shapes.append(("ellipse", (230, 250, 282, 302), (232, 97, 60)))
    elif kind == "gem":
        shapes.append(("poly", [(256, 70), (420, 210), (350, 440), (162, 440), (92, 210)], main))
        shapes.append(("poly", [(256, 70), (350, 440), (256, 300)], accent))
    elif kind == "flower":
        shapes.append(("rect", (240, 260, 272, 460), (107, 196, 122)))
        for i in range(6):
            a = i * math.pi / 3
            cx = 256 + 100 * math.cos(a)
            cy = 210 + 100 * math.sin(a)
            shapes.append(("ellipse", (cx - 60, cy - 60, cx + 60, cy + 60), main))
        shapes.append(("ellipse", (206, 160, 306, 260), accent))
    elif kind == "lamp":
        shapes.append(("poly", [(160, 90), (352, 90), (410, 240), (102, 240)], main))
        shapes.append(("rect", (236, 240, 276, 420), (96, 66, 48)))
        shapes.append(("ellipse", (160, 400, 352, 460), accent))
    elif kind == "rocket":
        shapes.append(("ellipse", (176, 130, 336, 420), main))
        shapes.append(("poly", [(176, 330), (106, 440), (196, 400)], accent))
        shapes.append(("poly", [(336, 330), (406, 440), (316, 400)], accent))
        shapes.append(("ellipse", (216, 200, 296, 280), (160, 220, 245)))
        shapes.append(("poly", [(206, 420), (256, 500), (306, 420)], (245, 178, 66)))
    elif kind == "cup":
        shapes.append(("rect", (120, 180, 340, 420), main))
        shapes.append(("ellipse", (300, 220, 420, 360), accent))
        shapes.append(("ellipse", (150, 210, 310, 260), (96, 66, 48)))
    elif kind == "egg":
        shapes.append(("ellipse", (150, 90, 362, 440), main))
        shapes.append(("ellipse", (190, 150, 256, 210), (255, 255, 255)))
    else:
        rng = random.Random(f"{kind}-{variant}")
        shapes.append(("ellipse", (100, 120, 412, 420), main))
        shapes.append(("rect", (190, 250, 322, 380), accent))
        for _ in range(3):
            cx = rng.randint(150, 360)
            cy = rng.randint(160, 380)
            shapes.append(("ellipse", (cx - 30, cy - 30, cx + 30, cy + 30), rng.choice(PALETTE)))
    return shapes


def object_catalog(count):
    kinds = ["apple", "book", "sword", "shield", "key", "house", "car", "boat", "tree",
             "cloud", "star", "mushroom", "crown", "gem", "flower", "lamp", "rocket", "cup", "egg"]
    names = {
        "apple": "apple", "book": "book", "sword": "sword", "shield": "shield", "key": "key",
        "house": "house", "car": "car", "boat": "boat", "tree": "tree", "cloud": "cloud",
        "star": "star", "mushroom": "mushroom", "crown": "crown", "gem": "gem",
        "flower": "flower", "lamp": "lamp", "rocket": "rocket", "cup": "cup", "egg": "egg",
    }
    creatures = [
        ("cat", dict(ears="pointy", tail=True)),
        ("dog", dict(ears="round", tail=True)),
        ("rabbit", dict(ears="long", tail=True)),
        ("bear", dict(ears="round", tail=False, legs=True)),
        ("bird", dict(wings=True, beak=True, ears=None, tail=False, legs=True)),
        ("owl", dict(wings=True, beak=True, ears="pointy", tail=False)),
        ("dragon", dict(wings=True, horns=True, spikes=True, teeth=True, ears=None)),
        ("dino", dict(spikes=True, tail=True, teeth=True, ears=None)),
        ("turtle", dict(shell=True, ears=None, tail=False)),
        ("lizard", dict(long_neck=False, spikes=True, tail=True, ears=None)),
        ("fox", dict(ears="pointy", tail=True)),
        ("pig", dict(ears="pointy", tail=True)),
        ("cow", dict(horns=True, ears="round", tail=True)),
        ("sheep", dict(ears="round", tail=True)),
        ("mouse", dict(ears="round", tail=True)),
        ("fish", dict(wings=True, legs=False, tail=True, ears=None)),
        ("frog", dict(ears="round", legs=True, tail=False)),
        ("monkey", dict(ears="round", tail=True)),
    ]
    items = []
    for i in range(len(kinds)):
        items.append((kinds[i], f"{names[kinds[i]]}", "object"))
    for i, (slug, kw) in enumerate(creatures):
        items.append((slug, slug, "creature", kw))
    rng = random.Random(20261225)
    out = []
    idx = 0
    while len(out) < count:
        kind, name, category, *rest = items[idx % len(items)]
        variant = idx // len(items)
        main = PALETTE[(idx * 3 + 1) % len(PALETTE)]
        accent = PALETTE[(idx * 3 + 5) % len(PALETTE)]
        if category == "creature":
            kw = rest[0]
            shapes = creature(main, accent, **kw)
        else:
            shapes = object_shape(kind, main, accent, variant)
        slug = f"scribble-{kind}" + (f"-v{variant + 1}" if variant else "")
        out.append({
            "slug": slug,
            "name": name,
            "category": category,
            "variant": variant,
            "shapes": shapes,
        })
        idx += 1
        rng.random()
    return out


def render(item, out_path: Path):
    img = Image.new("RGBA", (SIZE, SIZE), (255, 255, 255, 0))
    draw = ImageDraw.Draw(img)
    draw_shapes(draw, item["shapes"])
    # Soft flatten onto white so the tracer sees clean edges like the upstream example.
    white = Image.new("RGB", img.size, (255, 255, 255))
    white.paste(img, mask=img.getchannel("A"))
    white.save(out_path)
    return img


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--out", default="art-sources/objects")
    p.add_argument("--count", type=int, default=120)
    args = p.parse_args()
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    catalog = object_catalog(max(1, args.count))
    entries = []
    for item in catalog:
        path = out_dir / f"{item['slug']}.png"
        render(item, path)
        entries.append({
            "id": f"scribble.{item['slug']}",
            "slug": item["slug"],
            "name": item["name"],
            "category": item["category"],
            "style": "scribblenauts-inspired bold outline + flat fill (original procedural art)",
            "license": "CC0-1.0",
            "png": path.name,
            "width": SIZE,
            "height": SIZE,
        })
    (out_dir / "manifest.json").write_text(json.dumps({
        "schemaVersion": 1,
        "note": "Original CC0 Scribblenauts-inspired reference rasters for Unlimited-SVG tracing. Not production assets.",
        "count": len(entries),
        "entries": entries,
    }, indent=2) + "\n", encoding="utf-8")
    print(f"scribble objects: {len(entries)} generated -> {out_dir}")


if __name__ == "__main__":
    main()
