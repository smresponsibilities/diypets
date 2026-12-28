#!/usr/bin/env python3
"""Automated Sprite & GIF Visual Validation Pipeline for DIYPets."""
import base64, io, os, re, sys
from PIL import Image, ImageDraw

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT_DIR = os.path.join(ROOT, "target", "visual-audit")
os.makedirs(OUT_DIR, exist_ok=True)

PETS = ["highland_cow", "dog", "polar_bear", "goat", "stegosaurus"]
errors = []
strip_rows = []


def is_neutral_white_grey(r, g, b):
    sat = max(r, g, b) - min(r, g, b)
    lum = (r + g + b) / 3.0
    return sat <= 10 and 180 <= lum <= 224 and (b - r) <= 6


def count_trapped_neutral_pockets(tile):
    """Trapped white/grey checkerboard pockets enclosed inside the sprite."""
    w, h = tile.size
    px = tile.load()
    seen = set()
    count = 0
    for y in range(h):
        for x in range(w):
            if (x, y) in seen:
                continue
            r, g, b, a = px[x, y]
            if a == 0 or not is_neutral_white_grey(r, g, b):
                seen.add((x, y))
                continue
            stack = [(x, y)]
            seen.add((x, y))
            comp = []
            touches_edge = False
            while stack:
                cx, cy = stack.pop()
                comp.append((cx, cy))
                if cx == 0 or cy == 0 or cx == w - 1 or cy == h - 1:
                    touches_edge = True
                for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
                    if nx < 0 or nx >= w or ny < 0 or ny >= h:
                        touches_edge = True
                        continue
                    if (nx, ny) in seen:
                        continue
                    rr, gg, bb, aa = px[nx, ny]
                    if aa == 0:
                        touches_edge = True
                        seen.add((nx, ny))
                        continue
                    if is_neutral_white_grey(rr, gg, bb):
                        seen.add((nx, ny))
                        stack.append((nx, ny))
            if not touches_edge and len(comp) >= 10:
                count += 1
    return count


def validate_blank_fixture():
    fixture_path = os.path.join(ROOT, "docs", "assets", "test", "blank_4limb.png")
    if not os.path.isfile(fixture_path):
        return
    fx = Image.open(fixture_path).convert("RGBA")
    if fx.size != (128, 128):
        errors.append(f"[blank_4limb] Expected 128x128 fixture, got {fx.size}")
    w, h = fx.size
    px = fx.load()
    for cx, cy in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)):
        if px[cx, cy][3] != 0:
            errors.append(f"[blank_4limb] Corner ({cx},{cy}) is not transparent")
    pockets = count_trapped_neutral_pockets(fx)
    if pockets:
        errors.append(f"[blank_4limb] Trapped neutral background pockets: {pockets}")
    aligned = True
    for by in range(0, h, 4):
        for bx in range(0, w, 4):
            c = px[bx, by]
            for dy in range(4):
                for dx in range(4):
                    if px[bx + dx, by + dy] != c:
                        aligned = False
                        break
                if not aligned:
                    break
            if not aligned:
                break
        if not aligned:
            break
    if not aligned:
        errors.append("[blank_4limb] Fixture is not aligned to 4x integer native pixel blocks")


validate_blank_fixture()

for pid in PETS:
    xp = os.path.join(ROOT, "assets", pid, "deskpet.xml")
    if not os.path.isfile(xp):
        errors.append(f"[{pid}] Missing {xp}")
        continue
    txt = open(xp, "r", encoding="utf-8").read()
    m = re.search(r"<Png[^>]*>([\s\S]*?)</Png>", txt, re.I)
    tx = int(re.search(r"<TilesX>(\d+)</TilesX>", txt, re.I).group(1))
    ty = int(re.search(r"<TilesY>(\d+)</TilesY>", txt, re.I).group(1))
    sheet = Image.open(io.BytesIO(base64.b64decode(m.group(1).strip()))).convert("RGBA")
    tw, th = sheet.width // tx, sheet.height // ty

    t0 = sheet.crop((0, 0, tw, th))
    for cx, cy in ((0, 0), (tw - 1, 0), (0, th - 1), (tw - 1, th - 1)):
        if t0.getpixel((cx, cy))[3] != 0:
            errors.append(f"[{pid}] Tile 0 corner ({cx},{cy}) is not transparent")
    pockets = count_trapped_neutral_pockets(t0)
    if pockets:
        errors.append(f"[{pid}] Trapped neutral white/grey background pockets: {pockets}")

    m_idle = re.search(r'<Animation[^>]*id="2"[^>]*>([\s\S]*?)</Animation>', txt, re.I)
    idle_ids = [int(x) for x in re.findall(r"<Frame>(\d+)</Frame>", m_idle.group(1))] if m_idle else [0]
    m_walk = re.search(r'<Animation[^>]*id="1"[^>]*>([\s\S]*?)</Animation>', txt, re.I)
    walk_ids = [int(x) for x in re.findall(r"<Frame>(\d+)</Frame>", m_walk.group(1))][:4] if m_walk else [0, 1, 2, 3]
    while len(walk_ids) < 4:
        walk_ids.append(walk_ids[-1])

    seq = [idle_ids[0]] + walk_ids
    bottoms = []
    areas = []
    zoom_frames = []
    for fid in seq:
        tile = sheet.crop(((fid % tx) * tw, (fid // tx) * th, (fid % tx + 1) * tw, (fid // tx + 1) * th))
        bb = tile.getbbox()
        if bb:
            bottoms.append(bb[3])
        areas.append(sum(1 for px in tile.getdata() if px[3] > 0))
        zoom_frames.append(tile.resize((128, 128), Image.NEAREST))

    if areas and areas[0] > 0:
        deviation = max(abs(a - areas[0]) / areas[0] for a in areas)
        if deviation > 0.15:
            errors.append(f"[{pid}] Anti-smear silhouette area deviation too high: {areas} ({deviation:.2%})")

    walk_bottoms = bottoms[1:] if len(bottoms) > 1 else bottoms
    if walk_bottoms and (max(walk_bottoms) - min(walk_bottoms)) > 4:
        errors.append(f"[{pid}] Foot baseline jitter too high across walk: {walk_bottoms}")

    gif_frames = []
    for zf in zoom_frames[1:]:
        bg = Image.new("RGBA", (144, 144), (23, 44, 50, 255))
        bg.alpha_composite(zf, (8, 8))
        gif_frames.append(bg.convert("P", palette=Image.ADAPTIVE))
    gif_frames[0].save(
        os.path.join(OUT_DIR, f"{pid}_walk.gif"),
        save_all=True, append_images=gif_frames[1:], duration=135, loop=0,
    )
    strip_rows.append((pid, zoom_frames))

if strip_rows:
    cw, ch = 5 * 136 + 150, len(strip_rows) * 144 + 24
    cs = Image.new("RGBA", (cw, ch), (14, 18, 24, 255))
    draw = ImageDraw.Draw(cs)
    for r_idx, (pid, zframes) in enumerate(strip_rows):
        y = 16 + r_idx * 144
        draw.text((14, y + 54), pid, fill=(230, 237, 243, 255))
        for c_idx, zf in enumerate(zframes):
            x = 145 + c_idx * 136
            draw.rectangle((x, y, x + 128, y + 128), fill=(23, 44, 50, 255), outline=(64, 78, 92, 255))
            cs.alpha_composite(zf, (x, y))
    cs.save(os.path.join(OUT_DIR, "contact_sheet.png"), "PNG")
    print(f"Generated contact_sheet.png & walk GIFs in {OUT_DIR}")

if errors:
    for e in errors:
        print("VALIDATION ERROR:", e, file=sys.stderr)
    sys.exit(1)
print("All sprite visual invariants passed!")
