"""Compare checked-in legacy sprite references. Does not load or approve a pack."""
import argparse
import hashlib
from collections import defaultdict
from pathlib import Path

from PIL import Image, ImageDraw, ImageSequence

ROOT = Path(__file__).resolve().parents[1] / "docs" / "sprite-references"


def palette_pattern(rgba):
    """Canonical indices by first appearance, not palette order in the PNG."""
    palette = {}
    indices = bytearray()
    raw = rgba.tobytes()
    for offset in range(0, len(raw), 4):
        r, g, b, a = raw[offset:offset + 4]
        key = (r, g, b, a) if a else (0, 0, 0, 0)
        index = palette.setdefault(key, len(palette))
        indices.extend(index.to_bytes(4, "big"))
    return bytes(indices)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def audit(root, contact_sheet=None):
    groups = defaultdict(list)
    sheet = Image.new("RGB", (600, 14 * 72), "#20252a") if contact_sheet else None
    for issue in range(23, 37):
        folder = root / str(issue)
        with Image.open(folder / "strip.png") as source:
            if source.size != (128, 32):
                raise ValueError(f"#{issue}: expected a 128 x 32 reference strip, got {source.size}")
            strip = source.convert("RGBA")
        frames = [strip.crop((x, 0, x + 32, 32)) for x in range(0, strip.width, 32)]
        masks = [frame.getchannel("A") for frame in frames]
        boxes = [mask.getbbox() for mask in masks]
        if any(box is None for box in boxes):
            raise ValueError(f"#{issue}: empty frame")
        bottoms = [box[3] - 1 for box in boxes]
        corners_clear = all(mask.getpixel(corner) == 0 for mask in masks
                            for corner in ((0, 0), (31, 0), (0, 31), (31, 31)))
        groups[(digest(strip.getchannel("A").tobytes()), digest(palette_pattern(strip)))].append(issue)
        with Image.open(folder / "walk.gif") as gif:
            durations, views = [], []
            for frame in ImageSequence.Iterator(gif):
                durations.append(frame.info.get("duration"))
                views.append(digest(frame.convert("RGBA").tobytes()))
        if not views:
            raise ValueError(f"#{issue}: empty walk GIF")
        print(f"#{issue}: frames={len(set(f.tobytes() for f in frames))}/4 "
              f"ground_y={bottoms} clear_corners={corners_clear} "
              f"walk_ms={durations} first_equals_last={views[0] == views[-1]}")
        if sheet is not None:
            y = (issue - 23) * 72
            ImageDraw.Draw(sheet).text((12, y + 21), f"#{issue}", fill="white")
            for i, frame in enumerate(frames):
                tile = frame.resize((64, 64), Image.Resampling.NEAREST)
                sheet.paste(tile, (110 + i * 120, y + 4), tile)
    for (alpha, indexed), issues in groups.items():
        print(f"same-alpha-and-color-layout {issues}: alpha={alpha} color_layout={indexed}")
    # Exclude GIF playback, flattened contact sheets and icons from loadability claims.
    for issue in range(37, 46):
        folder = root / str(issue)
        with Image.open(folder / "contact_sheet.png") as contact, Image.open(folder / "walk.gif") as walk:
            for frame in ImageSequence.Iterator(walk):
                frame.load()
            print(f"#{issue}: contact={contact.width}x{contact.height} walk_frames={walk.n_frames} "
                  f"source_xml={(folder / 'deskpet.xml').is_file()} source_strip={(folder / 'strip.png').is_file()}")
    if sheet is not None:
        sheet.save(contact_sheet)
    return groups


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--contact-sheet", type=Path, help="write a 2x comparison of the original 32px cells")
    args = parser.parse_args()
    audit(ROOT, args.contact_sheet)
