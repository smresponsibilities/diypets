#!/usr/bin/env python3
"""Reproduce Triceratops #22 review files from the exact original #72 art.

This does not ship a pet or turn a visual failure into a successful release.
"""
import argparse
import base64
from hashlib import sha256
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from xml.etree import ElementTree as ET

from PIL import Image, ImageDraw, ImageOps

SOURCE = "d8b2c08ff504b949f1c417a41def544352242797"
ORIGIN = f"https://raw.githubusercontent.com/smresponsibilities/diypets/{SOURCE}/assets/triceratops/"
EXPECTED = {
    "deskpet.xml": "6bbe14c828bd1bb8e01ec4a71ec82dd85f6c81ad039767a48b8fc4b6f599f9ed",
    "strip.png": "579305312ecca62cf992bdb1f6d5f5d14f6cfd6c926244d930aeffd454372abe",
    "icon.png": "73a7487436315e318226c15c1fd3d7a35224a97d84e541cd3ea3d08b93a5298b",
}
TILE, COLS, ROWS = 128, 16, 10
# Observed detached strips only; rectangles do not cut into the connected
# silhouette. Keep all other partially transparent pixels (and dust FX).
DEBRIS = {
    33: (0, 0, 128, 40),
    43: (48, 0, 88, 30),
    47: (48, 0, 88, 30),
    51: (48, 0, 88, 30),
    53: (115, 0, 128, 128),
}
SHEETS = {
    "01-gait-contacts": [2, 127, 3, 128],
    "02-idle-and-turn-review": [0, 1, 2, 3],
    "03-fall-and-rest-review": [45, 46, 32, 33],
    "04-frill-action": [52, 53, 54, 55],
}
KNOWN_GAPS = [
    "No independently signed-off master or full 16-frame gait sequence recovered from #72.",
    "ID 7 reuses walk cells; an authored turn is not demonstrated.",
    "ID 19 reuses grounded cells; isolated wall-grip playback is not demonstrated.",
    "Four preview grids are evidence for review, not a full pass of Golden Reference #73.",
    "Native interactive render, studio import and per-pet peak RSS not yet certified.",
]


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def fetch(folder):
    for filename in EXPECTED:
        with urlopen(ORIGIN + filename, timeout=25) as response:
            data = response.read(3_000_001)
        require(len(data) <= 3_000_000, f"{filename}: oversized source")
        require(sha256(data).hexdigest() == EXPECTED[filename], f"{filename}: source hash mismatch")
        (folder / filename).write_bytes(data)


def read_original(src):
    inputs = {filename: (src / filename).read_bytes() for filename in EXPECTED}
    for filename, data in inputs.items():
        require(sha256(data).hexdigest() == EXPECTED[filename], f"{filename}: source hash mismatch")
    tree = ET.fromstring(inputs["deskpet.xml"])
    png = tree.find("Image/Png")
    require(base64.b64decode(png.text, validate=True) == inputs["strip.png"],
            "embedded source PNG differs from strip.png")
    sheet = Image.open(io.BytesIO(inputs["strip.png"])).convert("RGBA")
    require(sheet.size == (COLS * TILE, ROWS * TILE), "original atlas dimensions changed")
    require((tree.findtext("Image/TilesX"), tree.findtext("Image/TilesY"),
             tree.findtext("Image/GroundY")) == ("16", "10", "119"), "unexpected XML grid")
    return tree, sheet, inputs["icon.png"]


def bbox(n):
    require(0 <= n < COLS * ROWS, f"out-of-bounds tile {n}")
    x, y = (n % COLS) * TILE, (n // COLS) * TILE
    return x, y, x + TILE, y + TILE


def atlas_with_cleanup(source):
    sheet = source.copy()
    edits = {}
    for n, rect in DEBRIS.items():
        tile = source.crop(bbox(n))
        pre_alpha = tile.crop(rect).getchannel("A")
        count = pre_alpha.width * pre_alpha.height - pre_alpha.histogram()[0]
        require(count > 0, f"expected detached sprite strip in cell {n}")
        tile.paste((0, 0, 0, 0), rect)
        if n == 53:
            tile = ImageOps.mirror(tile)
        sheet.paste(tile, bbox(n))
        edits[str(n)] = {"removed_alpha_pixels": count, "cleared_rect": list(rect),
                         "mirrored_for_left_facing": n == 53}
    return sheet, edits


def inspect(tree, sheet):
    clips = {}
    animations = tree.findall("Animation")
    lookup = {a.attrib["id"]: a for a in animations}
    require(len(lookup) == len(animations), "duplicate eSheep IDs")
    for aid in ("1", "2", "3", "4", "5", "7", "8", "9", "10", "13", "19"):
        require(aid in lookup, f"missing state {aid}")
    require(lookup["19"].find("Gravity") is None, "climb must not use Gravity")
    require(tree.find("Spawns/Spawn/Next").text in lookup, "bad spawn target")
    for aid, anim in lookup.items():
        frames = [int(node.text) for node in anim.findall("Sequence/Frame")]
        require(frames, f"state {aid}: empty frames")
        bottoms = []
        for frame in frames:
            tile = sheet.crop(bbox(frame))
            rect = tile.getchannel("A").getbbox()
            require(rect is not None, f"state {aid}: empty frame {frame}")
            require(rect[0] >= 2 and rect[1] >= 2 and rect[2] <= TILE-2 and rect[3] <= TILE-2,
                    f"state {aid}: frame {frame} violates transparent gutter")
            bottoms.append(rect[3]-1)
        for node in anim.findall(".//Next"):
            require(node.text in lookup, f"state {aid}: missing transition {node.text}")
        clips[aid] = {"name": anim.findtext("Name"), "frames": frames, "alpha_bottoms": bottoms}
    contacts = clips["1"]["alpha_bottoms"][:4]
    require(len(contacts) == 4 and all(abs(y-119) <= 2 for y in contacts), "grounded contact drift")
    return clips


def plate(tile, zoom):
    art = tile.resize((TILE*zoom, TILE*zoom), Image.Resampling.NEAREST)
    board = Image.new("RGBA", art.size, "#202530")
    draw = ImageDraw.Draw(board)
    for y in range(0, board.height, 8*zoom):
        for x in range(0, board.width, 8*zoom):
            if (y//(8*zoom) + x//(8*zoom)) % 2:
                draw.rectangle((x, y, x+8*zoom-1, y+8*zoom-1), fill="#343845")
    board.alpha_composite(art)
    return board.convert("RGB")


def proof_images(sheet, clips, out):
    for name, cells in SHEETS.items():
        for zoom in (1, 4):
            side = TILE * zoom
            grid = Image.new("RGBA", (2*side, 2*side))
            for i, n in enumerate(cells):
                cell = sheet.crop(bbox(n))
                if zoom == 4:
                    cell = plate(cell, zoom)
                grid.paste(cell, (i % 2 * side, i // 2 * side))
            grid.save(out / f"{name}-{zoom}x.png")
    for name, aid in [("walk", "1"), ("sleep", "13"), ("frill-action", "3")]:
        for zoom in (1, 2):
            images = [plate(sheet.crop(bbox(n)), zoom) for n in clips[aid]["frames"]]
            images[0].save(out / f"{name}-{zoom}x.gif", save_all=True, append_images=images[1:],
                           duration=140, loop=0, disposal=2)


def build_compact(tree, sheet, clips, out):
    """Keep exactly the referenced cells, preserving play order and all metadata."""
    compact = out / "compact"
    compact.mkdir(exist_ok=True)
    ids = sorted({n for clip in clips.values() for n in clip["frames"]})
    require(len(ids) == 27, "compact 9×3 grid must match the exact scoped candidate")
    remap = {old: new for new, old in enumerate(ids)}
    cols, rows = 9, 3
    target = Image.new("RGBA", (cols * TILE, rows * TILE))
    for old, new in remap.items():
        target.paste(sheet.crop(bbox(old)), (new % cols * TILE, new // cols * TILE))
    remapped = ET.fromstring(ET.tostring(tree))
    remapped.find("Image/TilesX").text = str(cols)
    remapped.find("Image/TilesY").text = str(rows)
    for node in remapped.findall("Animation/Sequence/Frame"):
        node.text = str(remap[int(node.text)])
    # Compare back to the already validated original so that moving cells cannot
    # change pixel data, frame order, speeds, transitions, or special state IDs.
    for anim in remapped.findall("Animation"):
        previous = clips[anim.attrib["id"]]["frames"]
        frames = [int(n.text) for n in anim.findall("Sequence/Frame")]
        require([ids[n] for n in frames] == previous, "compact XML changed playback order")
    for old, new in remap.items():
        x, y = new % cols * TILE, new // cols * TILE
        require(target.crop((x, y, x+TILE, y+TILE)).tobytes() == sheet.crop(bbox(old)).tobytes(),
                f"compact atlas altered old frame {old}")
    png = io.BytesIO()
    target.save(png, format="PNG")
    atlas = png.getvalue()
    remapped.find("Image/Png").text = base64.b64encode(atlas).decode("ascii")
    (compact / "strip.png").write_bytes(atlas)
    (compact / "deskpet.xml").write_bytes(ET.tostring(remapped, encoding="utf-8", xml_declaration=True))
    return {
        "atlas_tiles": len(ids),
        "output_index_to_original": ids,
        "atlas_sha256": sha256(atlas).hexdigest(),
        "source_argb_frame_bytes": COLS * ROWS * TILE**2 * 4,
        "compact_argb_frame_bytes": len(ids) * TILE**2 * 4,
        "scope": "DeskpetPack frame allocations only; not native process RSS",
    }


def build(src, out):
    tree, original, icon = read_original(src)
    sheet, edits = atlas_with_cleanup(original)
    clips = inspect(tree, sheet)
    out.mkdir(parents=True, exist_ok=True)
    png = io.BytesIO()
    sheet.save(png, format="PNG")
    atlas = png.getvalue()
    tree.find("Image/Png").text = base64.b64encode(atlas).decode("ascii")
    (out / "strip.png").write_bytes(atlas)
    (out / "deskpet.xml").write_bytes(ET.tostring(tree, encoding="utf-8", xml_declaration=True))
    (out / "icon.png").write_bytes(icon)
    proof_images(sheet, clips, out)
    compact = build_compact(tree, sheet, clips, out)
    receipt = {
        "source": SOURCE, "source_sha256": EXPECTED,
        "candidate_sha256": sha256(atlas).hexdigest(),
        "candidate_xml_sha256": sha256((out / "deskpet.xml").read_bytes()).hexdigest(),
        "ground_y": 119, "visible_state_cells": len({n for clip in clips.values() for n in clip["frames"]}),
        "edits": edits, "clips": clips, "compact": compact,
        "acceptance": "review-only", "remaining": KNOWN_GAPS,
    }
    (out / "receipt.json").write_text(json.dumps(receipt, indent=2)+"\n", encoding="utf-8")
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path,
                        help="Folder with pinned original files; when omitted, fetch the exact #72 ref")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.source_dir is None:
        with TemporaryDirectory(prefix="triceratops-original-") as tmp:
            src = Path(tmp)
            fetch(src)
            receipt = build(src, args.out)
    else:
        receipt = build(args.source_dir, args.out)
    print(json.dumps({k: receipt[k] for k in ("source", "visible_state_cells", "edits", "acceptance")},
                     indent=2))


if __name__ == "__main__":
    main()
