#!/usr/bin/env python3
"""Render the original #62 owl master and preview poses on an integer pixel grid.

Only review assets, never an installable DIYPets pack. Pillow is the sole dependency.
"""
import argparse
from collections import deque
import json
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageSequence

# 64 authored pixels → 128px native tile. Final row of planted talons: 117.
GRID, TILE, GROUND = 64, 128, 117
INK = "#211b29"
DEEP = "#49313b"
BARK = "#734640"
RUST = "#9d6148"
COPPER = "#c18359"
SAND = "#d7a36e"
BUFF = "#f0c88f"
CREAM = "#ffe5b3"
GOLD = "#efb749"
STRAW = "#ffdc79"
PUPIL = "#2d1d29"
GLINT = "#fff3d3"
NEAREST = Image.Resampling.NEAREST


def owl(clip="blink", phase=0):
    """Rasterize our polygon source; every pose shares wing, tail and feet."""
    image = Image.new("RGBA", (GRID, GRID))
    d = ImageDraw.Draw(image)
    y = ((0, 0, 1, 0) if clip == "blink" else (0, -1, -2, -1))[phase]
    x = (0, -1, -2, -1)[phase] if clip == "hoot" else 0

    def p(color, points):
        d.polygon(points, fill=color)

    def h(color, points):
        p(color, [(px + x, py + y) for px, py in points])

    def e(box, color):
        a, b, c, v = box
        d.ellipse((a + x, b + y, c + x, v + y), fill=color)

    # Tail tips trail down and behind. The feet draw in a fixed world position.
    p(INK, [(35,43),(47,43),(50,49),(55,54),(54,56),(49,56),(45,54),(41,54),(37,51)])
    p(DEEP, [(38,46),(47,46),(50,51),(53,54),(49,54),(45,52),(41,52)])
    p(RUST, [(42,47),(47,47),(50,52),(48,52),(45,50)])
    p(INK, [(29,51),(34,51),(35,55),(40,55),(41,57),(39,58),(30,58),(27,56)])
    p(SAND, [(30,54),(34,54),(34,56),(39,56),(39,57),(31,57),(29,56)])
    p(INK, [(19,52),(25,51),(27,54),(28,55),(31,56),(31,58),(18,58),(17,57),(15,57),(15,56),(18,54)])
    p(GOLD, [(20,54),(24,54),(24,56),(28,56),(29,57),(20,57),(19,56),(17,56)])
    d.point((19, 56), fill=STRAW)
    d.point((22, 55), fill=STRAW)

    # Plump breast, one folded near-side wing, far body in shadow.
    p(INK, [(18,29),(22,25),(36,23),(44,26),(48,31),(50,39),(49,47),
            (45,52),(39,54),(31,55),(24,55),(18,52),(14,47),(14,39)])
    p(DEEP, [(19,30),(25,25),(35,25),(43,27),(47,32),(48,40),
             (47,47),(43,51),(36,53),(27,53),(20,51),(16,47),(16,39)])
    p(SAND, [(19,33),(28,29),(35,33),(38,39),(37,45),(34,50),(31,53),
             (24,53),(19,51),(16,47),(16,41)])
    p(BUFF, [(19,35),(26,32),(30,34),(30,38),(32,41),(28,46),(22,49),
            (18,48),(17,45),(17,40)])
    p(COPPER, [(20,49),(26,47),(30,44),(33,40),(35,43),(35,47),(32,51),
               (27,53),(23,52)])
    for a, b in [(20,39),(25,42),(19,45),(24,49),(30,46),(29,50)]:
        p(BARK, [(a,b),(a+1,b),(a+2,b+1),(a+1,b+2),(a,b+1)])
    p(INK, [(33,30),(39,29),(46,32),(49,37),(49,45),(46,49),(41,51),(36,49),
            (34,46),(33,42),(31,38)])
    p(BARK, [(34,31),(39,31),(45,33),(47,38),(47,45),(44,48),
             (41,49),(37,48),(35,44),(34,40),(33,37)])
    p(RUST, [(35,32),(40,32),(44,34),(45,38),(43,43),(40,45),(37,43),
             (35,41),(34,37)])
    p(COPPER, [(36,33),(40,33),(43,35),(43,37),(41,39),(38,39),(35,37)])
    for a, b in [(35,39),(37,43),(40,46)]:
        p(DEEP, [(a,b),(a+2,b+1),(a+5,b-1),(a+4,b+1),(a+2,b+2)])
    d.line([(40,34),(43,36),(42,37)], fill=SAND)
    d.line([(45,39),(44,42)], fill=SAND)

    # Sculpted head, two separate feather tufts and a smaller far facial disk.
    h(INK, [(13,10),(15,7),(20,8),(24,12),(31,11),(35,7),(40,5),(43,7),
            (42,13),(46,16),(48,21),(48,28),(45,33),(40,36),(32,38),
            (25,37),(18,34),(14,30),(12,26),(12,18)])
    h(DEEP, [(14,11),(16,9),(21,11),(24,14),(31,13),(36,9),(41,7),(40,14),
             (44,17),(46,22),(46,27),(44,31),(39,34),(32,36),(25,35),(19,32),
             (15,28),(14,23)])
    h(RUST, [(16,11),(20,12),(23,15),(30,14),(36,11),(40,8),(39,14),(43,17),
             (44,21),(41,24),(36,25),(27,22),(19,21),(15,18)])
    h(COPPER, [(18,14),(22,17),(27,16),(32,16),(37,13),(39,13),(38,16),
               (32,19),(26,18),(20,20),(17,18)])
    h(SAND, [(14,21),(17,18),(21,17),(25,20),(27,24),(26,30),(22,33),
             (18,31),(15,27)])
    h(CREAM, [(15,22),(18,20),(21,20),(23,22),(24,26),(22,30),(19,30),(16,27)])
    h(SAND, [(25,21),(29,17),(34,17),(39,19),(43,23),(43,28),(40,32),
             (36,34),(31,34),(27,31),(24,26)])
    h(BUFF, [(26,22),(29,19),(34,19),(38,21),(41,24),(41,28),(38,31),
             (34,32),(30,31),(27,29),(25,26)])
    h(CREAM, [(26,23),(30,20),(34,20),(38,23),(39,26),(37,29),(33,31),
              (29,29),(26,27)])
    h(COPPER, [(39,32),(42,29),(41,32),(38,34),(35,35),(31,35),(31,34),(35,34)])
    h(BARK, [(22,18),(26,20),(27,22),(24,23),(23,22),(22,21)])
    h(BARK, [(25,21),(28,19),(32,18),(36,19),(34,20),(30,20),(27,23)])
    for fx, fy in [(16,16),(20,14),(26,15),(31,15),(35,13),(41,18)]:
        d.point((fx + x, fy + y), fill=SAND)

    # The full open eyes have tied-in brow shadow and single-pixel highlights.
    if phase == 0 or clip == "hoot":
        if clip == "hoot" and phase == 2:
            for a, b in [(16,20),(28,20)]:
                h(BARK, [(a,b+4),(a+2,b+2),(a+4,b+2),(a+6,b+4),
                          (a+4,b+3),(a+2,b+3)])
        else:
            e((16,21,22,27), PUPIL)
            e((17,22,21,26), GOLD)
            e((28,20,37,29), PUPIL)
            e((29,21,36,28), GOLD)
            e((31,22,35,27), STRAW)
            e((29,22,33,27), PUPIL)
            e((17,22,19,26), PUPIL)
            d.point((18 + x, 22 + y), fill=GLINT)
            d.point((30 + x, 22 + y), fill=GLINT)
            if clip == "hoot" and phase == 3:
                h(BARK, [(16,21),(21,21),(22,22),(16,22)])
                h(COPPER, [(28,20),(35,20),(36,21),(28,21)])
    elif phase == 2:
        h(DEEP, [(16,24),(18,26),(20,26),(22,24),(21,27),(18,27)])
        h(DEEP, [(28,24),(30,26),(34,27),(37,24),(36,27),(34,28),(30,27)])
    else:
        start = 22 if phase == 1 else 23
        e((17,start,22,26), PUPIL)
        e((29,start,36,28), PUPIL)
        h(GOLD, [(33,25),(35,25),(35,27),(33,27)])
        d.point((30 + x, 25 + y), fill=GLINT)
        h(BARK, [(16,start),(22,start),(21,start+1),(17,start+1)])
        h(COPPER, [(28,start),(36,start),(35,start+1),(29,start+1)])

    # Small hooked left beak; hoot extends the lower jaw while retaining the hook.
    if clip == "hoot" and phase:
        gap = (0, 2, 5, 3)[phase]
        h(INK, [(22,26),(27,26),(30,30),(28,32+gap),(24,33+gap),
                (21,31+gap),(20,29),(19,28)])
        h(BARK, [(22,29),(27,29),(28,31),(26,31+gap),(23,31+gap)])
        h(GOLD, [(21,30+gap),(24,31+gap),(26,30+gap),(26,32+gap),(24,32+gap)])
    else:
        h(INK, [(22,26),(27,26),(29,29),(27,32),(24,34),(22,32),(22,30),(19,29),(19,28)])
    h(GOLD, [(22,27),(26,27),(27,29),(25,31),(24,30),(23,29),(21,29),(20,28)])
    d.point((23 + x, 27 + y), fill=STRAW)
    return image.resize((TILE, TILE), NEAREST)


def checker(width, height):
    pic = Image.new("RGBA", (width, height), "#292731")
    draw = ImageDraw.Draw(pic)
    for y in range(0, height, 16):
        for x in range(0, width, 16):
            if (x // 16 + y // 16) % 2:
                draw.rectangle((x, y, x + 15, y + 15), fill="#382f39")
    return pic


def grid(frames):
    pic = Image.new("RGBA", (TILE * 2, TILE * 2))
    for i, frame in enumerate(frames):
        pic.paste(frame, (i % 2 * TILE, i // 2 * TILE))
    return pic


def largest_component(alpha):
    """Count the joined silhouette on the authored grid (4-connected pixels)."""
    a = alpha.resize((GRID, GRID), NEAREST)
    size = a.width
    opaque = {(x, y) for y in range(size) for x in range(size) if a.getpixel((x, y))}
    start = next(iter(opaque))
    todo = deque([start])
    seen = {start}
    while todo:
        x, y = todo.popleft()
        for point in ((x-1,y),(x+1,y),(x,y-1),(x,y+1)):
            if point in opaque and point not in seen:
                seen.add(point)
                todo.append(point)
    return len(seen), len(opaque)


def validate(frames, master):
    anchor = (24, 98, 96, 128)
    for frame in frames:
        assert frame.size == (TILE, TILE)
        assert frame.resize((GRID, GRID), NEAREST).resize((TILE, TILE), NEAREST).tobytes() == frame.tobytes()
        alpha = frame.getchannel("A")
        assert set(alpha.tobytes()) == {0, 255}
        connected, opaque = largest_component(alpha)
        assert connected == opaque, (connected, opaque)
        assert alpha.getbbox()[3] - 1 == GROUND
        assert all(alpha.getpixel(p) == 0 for p in ((0,0),(0,127),(127,0),(127,127)))
        assert master.crop(anchor).tobytes() == frame.crop(anchor).tobytes()
        assert alpha.getbbox()[0] >= 12 and alpha.getbbox()[2] <= 116
    head = (12, 8, 98, 80)
    count = []
    for a, b in zip(frames, frames[1:] + frames[:1]):
        mask = ImageChops.difference(a.crop(head).convert("RGB"), b.crop(head).convert("RGB"))
        data = mask.tobytes()
        count.append(sum(data[i:i+3] != b"\0\0\0" for i in range(0, len(data), 3)))
    assert all(20 <= n <= 2500 for n in count), count
    return count


def matte(frame, scale):
    w = TILE * scale
    pic = checker(w, w)
    pic.alpha_composite(frame.resize((w,w), NEAREST))
    return pic.convert("RGB")


def build(out):
    out.mkdir(parents=True, exist_ok=True)
    master = owl()
    master.save(out / "master.png")
    report = {"native_px": TILE, "design_grid_px": GRID, "bottom_opaque_y": GROUND,
              "single_connected_silhouette": True, "identical_feet_and_tail_crop": True,
              "alpha_only_0_or_255": True, "pixel_grid_roundtrip": True, "clips": {}}
    labels = {"blink": ["rest", "half-lid", "closed", "re-open"],
              "hoot": ["rest", "inhale", "open call", "release"]}
    board = Image.new("RGB", (TILE * 4, (TILE + 28) * 2), "#1d1b23")
    d = ImageDraw.Draw(board)
    for row, clip in enumerate(labels):
        frames = [owl(clip, phase) for phase in range(4)]
        changes = validate(frames, master)
        # Re-export practical alpha sheets and read back GIF frames/loop timing.
        grid(frames).save(out / f"{clip}-sheet.png")
        for scale in (1, 2):
            background = [matte(f, scale) for f in frames]
            dest = out / f"{clip}-{scale}x.gif"
            background[0].save(dest, save_all=True, append_images=background[1:],
                               duration=140, loop=0, disposal=2)
            with Image.open(dest) as gif:
                assert gif.n_frames == 4 and gif.info["loop"] == 0
                for i, frame in enumerate(ImageSequence.Iterator(gif)):
                    assert frame.info["duration"] == 140
                    assert frame.convert("RGB").tobytes() == background[i].tobytes()
        for i, frame in enumerate(frames):
            x, y = i * TILE, row * (TILE + 28)
            d.text((x + 6, y + 7), f"{clip} / {labels[clip][i]}", fill="#ffe5b3")
            board.paste(matte(frame, 1), (x, y + 28))
        report["clips"][clip] = {"frames": 4, "gif_frame_ms": 140,
                                 "head_pixels_changed_each_step_and_wrap": changes}
    board.resize((board.width * 4, board.height * 4), NEAREST).save(out / "contact-sheet.png")
    (out / "validation.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("out", type=Path, help="destination directory for previews")
    build(cli.parse_args().out)
