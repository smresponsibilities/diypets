"""Generate a playback-accurate review sheet for legacy Sparrow issue #43.

The source files are pinned. No original image is retouched or used as an atlas.
"""
from __future__ import annotations

import argparse
from collections import deque
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageSequence


HERE = Path(__file__).resolve().parent
REFS = HERE.parents[1] / "sprite-references" / "43"
CELL = 128
SOURCE_SHA256 = {
    "contact_sheet.png": "f11020166403dcfbdfbada721105ffe6d317fb184814e8ef3be5e1437f683c4d",
    "preview.gif": "d764a01aaa212c8b58cc52b1fe1481ef2959969ef3f4313f32c4efc122a796a3",
    "walk.gif": "adff59d622a66c30c1ebfd75050ece667a7ce65264bb0eba1037b83a1c45883d",
}
PALETTES = (
    ((232, 223, 208), (248, 243, 233)),
    ((55, 64, 72), (72, 82, 92)),
)


def pinned(folder):
    out = {}
    for name, expected in SOURCE_SHA256.items():
        data = (folder / name).read_bytes()
        if sha256(data).hexdigest() != expected:
            raise ValueError(f"archive file changed, review the source before updating its pin: {name}")
        out[name] = data
    return out


def decode(data):
    with Image.open(BytesIO(data)) as im:
        if im.format != "GIF" or im.size != (CELL, CELL) or im.info.get("loop") != 0:
            raise ValueError("expected a native-size infinitely looping GIF")
        return [(f.convert("RGBA"), f.info["duration"]) for f in ImageSequence.Iterator(im)]


def component_sizes(im):
    remaining = {idx for idx, alpha in enumerate(im.getchannel("A").get_flattened_data()) if alpha}
    sizes = []
    while remaining:
        queue = deque([remaining.pop()])
        size = 1
        while queue:
            i = queue.popleft()
            x, y = i % CELL, i // CELL
            for ny in range(max(0, y - 1), min(CELL, y + 2)):
                for nx in range(max(0, x - 1), min(CELL, x + 2)):
                    j = CELL * ny + nx
                    if j in remaining:
                        remaining.remove(j)
                        queue.append(j)
                        size += 1
        sizes.append(size)
    return sorted(sizes, reverse=True)


def changed(a, b):
    return sum(left != right for left, right in zip(a.get_flattened_data(), b.get_flattened_data()))


def inspect(walk, preview, contact):
    if [d for _, d in walk] != [140] * 8 or [d for _, d in preview] != [200] * 8:
        raise ValueError("unexpected frame count or durations")
    frames = [f for f, _ in walk]
    raw = [f.tobytes() for f in frames]
    if len(set(raw)) != 8 or raw != [f.tobytes() for f, _ in preview]:
        raise ValueError("reference GIFs do not have the same unique pose sequence")
    if contact.size != (10 * CELL * 4, CELL * 4):
        raise ValueError("unexpected contact sheet size")
    tile = CELL * 4
    cells = [
        contact.crop((i * tile, 0, (i + 1) * tile, tile)).tobytes()
        for i in range(10)
    ]
    return {
        "schema": 1,
        "source_sha256": SOURCE_SHA256,
        "archive_montage_cells": 10,
        "archive_montage_identical_cell_pairs_1_based": [
            [j + 1, i + 1] for i in range(10) for j in range(i) if cells[i] == cells[j]
        ],
        "playback_frames": 8,
        "playback_indices": list(range(1, 9)),
        "playback_durations_ms": {"walk": [d for _, d in walk], "preview": [d for _, d in preview]},
        "rgba_hashes": [sha256(p).hexdigest() for p in raw],
        "alpha_component_sizes_8_connected": [component_sizes(f) for f in frames],
        "alpha_bounds_ltrb_exclusive_right_bottom": [list(f.getbbox()) for f in frames],
        "rgba_adjacent_pixels": [changed(a,b) for a,b in zip(frames, frames[1:])],
        "rgba_wrap_pixels": changed(frames[-1], frames[0]),
        "playback_or_source_modified": False,
        "ground_lock_established": False,
        "runtime_atlas_tested": False,
    }


def composite(frame, dark=False):
    colors = PALETTES[dark]
    grid = Image.new("RGB", (CELL, CELL), colors[0])
    d = ImageDraw.Draw(grid)
    for y in range(0, CELL, 8):
        for x in range(0, CELL, 8):
            if (x // 8 + y // 8) % 2:
                d.rectangle((x, y, x + 7, y + 7), fill=colors[1])
    grid.paste(frame, mask=frame.getchannel("A"))
    return grid


def sheet(walk):
    out = Image.new("RGB", (CELL * 8, 344), "#20252a")
    d = ImageDraw.Draw(out)
    for dark, start, title in (
        (False, 0, "SPARROW / DECODED WALK FRAMES / 128 PX / 140 MS"),
        (True, 172, "SAME FRAME ORDER ON DARK CHECKERBOARD; FOOTPRINT IS NOT A FLOOR ANCHOR"),
    ):
        d.text((8, start + 7), title, fill="#e7edf0")
        for i, (frame, dt) in enumerate(walk):
            out.paste(composite(frame, dark), (i * CELL, start + 22))
            d.text((i * CELL + 6, start + 153), f"{i+1} · bottom {frame.getbbox()[3]-1}", fill="#e7edf0")
    return out


def export(folder, dest):
    raw = pinned(folder)
    walk, preview = decode(raw["walk.gif"]), decode(raw["preview.gif"])
    with Image.open(BytesIO(raw["contact_sheet.png"])) as contact:
        receipt = inspect(walk, preview, contact)
    dest.mkdir(parents=True, exist_ok=True)
    sheet(walk).save(dest / "playback-sheet.png")
    (dest / "receipt.json").write_text(json.dumps(receipt, indent=2)+"\n", encoding="utf-8")
    return receipt


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, default=REFS)
    p.add_argument("--out", type=Path, default=HERE)
    opts = p.parse_args()
    export(opts.source, opts.out)
