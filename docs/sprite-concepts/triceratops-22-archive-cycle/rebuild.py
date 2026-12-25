"""Trim archive-only Triceratops #22 walk into a single unaltered eight-pose loop.

The 200ms source defines the pose cycle. The 140ms source contains the same cycle
and an exact two-pose replay at its end. No frames are re-encoded or repainted.
"""
import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageSequence

HERE = Path(__file__).resolve().parent
REFS = HERE.parents[1] / "sprite-references" / "22"
SIZE = (128, 128)
PINS = {
    "preview.gif": "f433f0a54f56a147d065b4395514df037695a1d27392efd231fed331646a1e2e",
    "preview_walk.gif": "3678f27765b81ef318f72db945ebffcd140990ab71f9f75af2ce0af8874d0316"
}
CUT = 8


def pinned(folder, name):
    data = (folder / name).read_bytes()
    if sha256(data).hexdigest() != PINS[name]:
        raise ValueError(f"source bytes changed: {name}")
    return data


def decode(data):
    with Image.open(BytesIO(data)) as im:
        if im.format != "GIF" or im.size != SIZE or im.info.get("loop") != 0:
            raise ValueError("expected an infinitely repeating GIF at 128px")
        return [(frame.convert("RGBA"), frame.info["duration"]) for frame in ImageSequence.Iterator(im)]


def gif_frame_starts(raw):
    """Locate each frame's Graphic Control Extension using GIF block sizes."""
    def subblocks(pos):
        while pos < len(raw):
            count = raw[pos]
            pos += count + 1
            if not count:
                return pos
        raise ValueError("truncated GIF subblocks")

    def table_end(pos, flags):
        return pos + (3 * (2 << (flags & 7)) if flags & 0x80 else 0)

    if len(raw) < 14 or raw[:6] not in (b"GIF89a", b"GIF87a"):
        raise ValueError("invalid GIF header")
    starts = []
    pos = table_end(13, raw[10])
    control = None
    while pos < len(raw):
        marker = raw[pos]
        if marker == 0x21 and pos + 2 < len(raw):
            label = raw[pos + 1]
            if label == 0xF9:
                if control is not None or pos + 7 >= len(raw) or raw[pos + 2] != 4 or raw[pos + 7] != 0:
                    raise ValueError("unexpected graphics control")
                control = pos
            elif label != 0xFF or control is not None or starts:
                raise ValueError("unexpected extension")
            pos = subblocks(pos + 2)
        elif marker == 0x2C and control is not None and pos + 10 < len(raw):
            starts.append(control)
            data_start = table_end(pos + 10, raw[pos + 9])
            pos = subblocks(data_start + 1)  # skip minimum code size
            control = None
        elif marker == 0x3B and pos == len(raw) - 1 and control is None:
            return starts
        else:
            raise ValueError("unexpected GIF block")
    raise ValueError("missing GIF trailer")


def decoded_pixels(frames):
    return [frame.tobytes() for frame, _ in frames]


def one_cycle(walk, preview):
    old, reference = decode(walk), decode(preview)
    a, b = decoded_pixels(old), decoded_pixels(reference)
    spans = gif_frame_starts(walk)
    if len(spans) != 10 or len(a) != 10 or len(b) != CUT or len(set(b)) != CUT:
        raise ValueError("unexpected number of authored poses")
    if a[:CUT] != b or a[CUT:] != b[:2]:
        raise ValueError("suffix isn't an exact replay of the first two authored poses")
    if [d for _, d in old] != [140]*10 or [d for _, d in reference] != [200]*CUT:
        raise ValueError("unexpected source timing")
    out = walk[:spans[CUT]] + b"\x3b"
    kept = decode(out)
    if decoded_pixels(kept) != b or [d for _, d in kept] != [140]*CUT:
        raise ValueError("serialized cycle changed frame pixels or timing")
    return out, old, kept


def sheet(old, kept):
    panel_width = 10 * SIZE[0]
    canvas = Image.new("RGB", (panel_width, 304), "#20252a")
    d = ImageDraw.Draw(canvas)
    for y, frames, title in (
        (0, old, "ARCHIVE WALK   10 x 140 ms   |   A B C D E F G H [A B] then A B again"),
        (152, kept, "REVIEW CYCLE   8 x 140 ms   |   A B C D E F G H then A B C"),
    ):
        d.text((8, y + 5), title, fill="#ffffff")
        for idx, (frame, _) in enumerate(frames):
            ox = idx * 128
            repeated = y == 0 and idx >= CUT
            light = idx % 2 == 0
            colors = ("#ece4d3", "#d8cdb8") if light else ("#5b646c", "#454f58")
            d.rectangle((ox, y+24, ox+127, y+151), fill=colors[0])
            for xc in range(16):
                for yc in range(16):
                    if (xc + yc) % 2:
                        cx, cy = ox+8*xc, y+24+8*yc
                        d.rectangle((cx, cy, cx+7, cy+7), fill=colors[1])
            canvas.paste(frame, (ox, y+24), frame.getchannel("A"))
            d.text((ox+4, y+27), f"{idx+1}  {chr(65+idx%CUT)}", fill="#191b1b" if light else "#ffffff")
            if repeated: d.rectangle((ox+1, y+24, ox+126, y+151), outline="#f39c51", width=2)
    return canvas


def export(folder, dest):
    walk, preview = pinned(folder,"preview_walk.gif"), pinned(folder,"preview.gif")
    out, old, kept = one_cycle(walk, preview)
    if any(frame.getpixel(c)[3] for frame, _ in kept for c in ((0,0),(127,0),(0,127),(127,127))):
        raise ValueError("nontransparent source corners")
    result = {
        "schema": 1,
        "referenceSha256": PINS,
        "outputSha256": sha256(out).hexdigest(),
        "archiveOrder": list("ABCDEFGHAB"),
        "cycleOrder": list("ABCDEFGH"),
        "frameDurationMs": 140,
        "archivePeriodMs": 1400,
        "reviewPeriodMs": 1120,
        "removedFrameNumbersOneBased": [9,10],
        "keptGifPrefixBitExact": True,
        "decodedFrameSha256": [sha256(im.tobytes()).hexdigest() for im, _ in kept],
        "originalArchiveModified": False,
        "nativeAssetOrRuntimeEvidence": False,
    }
    dest.mkdir(parents=True, exist_ok=True)
    (dest/"walk-single-cycle.gif").write_bytes(out)
    (dest/"receipt.json").write_text(json.dumps(result, indent=2)+"\n", encoding="utf-8", newline="\n")
    sheet(old, kept).save(dest/"contact-sheet.png")
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, default=REFS)
    p.add_argument("--out", type=Path, default=HERE)
    opts = p.parse_args()
    export(opts.source, opts.out)
