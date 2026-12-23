from __future__ import annotations

"""Build a review-only hover preview from issue #38's three checked-in references.
No atlas, game config, runtime code, or third-party image generation required.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path

from PIL import Image, ImageDraw

SIZE = (128, 128)
PERIOD = 140
# Pinned after decoding the repository references, not an arbitrary color-keying utility.
SOURCES = {"icon.png":"2ad2fa9b6a7a68071bd1915c8ad8e026aec68e1e46b2226aef8fd16e7b1e9882","walk.gif":"154519d7cf81c06aa9970d1d9fc30b8159767c2332042453ba2ee43190722c3b","preview.gif":"6f36c1ccf9714a8f61cce44f4d226291a94aefed8e5487de2615d8097ed421e4"}
# These are the actual bird's blue iris centers in the eight published GIF cells.
# Distinguish the iris from the smaller blue bill reflection in cell 2.
IRIS_WINDOWS = ((39,49,45,58), (32,48,39,57), (43,49,50,59), (41,48,48,57),
                (38,39,45,48), (32,41,39,50), (43,39,50,48), (41,41,48,50))
HOVER_Y = (52,52,51,51,51,51,52,52)


def get_inputs(folder):
    data = {}
    for name, expected in SOURCES.items():
        raw = (folder / name).read_bytes()
        if hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError(f"unexpected source: {name}; inspect and repin intentionally")
        data[name] = raw
    return data


def gce_slots(raw):
    """Parse blocks (never scan compressed bytes) and require independent full cells."""
    if not raw.startswith((b"GIF87a", b"GIF89a")) or len(raw) < 13:
        raise ValueError("invalid GIF header")
    if (int.from_bytes(raw[6:8],"little"),int.from_bytes(raw[8:10],"little")) != SIZE:
        raise ValueError("unexpected canvas")
    p = 13 + ((3 << ((raw[10] & 7) + 1)) if raw[10] & 128 else 0)
    slots = []
    image_count = 0
    def end_blocks(i):
        while i < len(raw):
            count=raw[i]; i+=1+count
            if not count: return i
        raise ValueError("unterminated data block")
    while p < len(raw):
        kind=raw[p]
        if kind==0x3b: break
        if kind==0x21:
            if raw[p+1]==0xf9:
                if raw[p+2]!=4 or not raw[p+3]&1 or raw[p+7]!=0 or len(slots)!=image_count:
                    raise ValueError("unexpected control extension")
                slots.append((p+4,p+6))  # little-endian delay, transparent color index
            p=end_blocks(p+2)
        elif kind==0x2c:
            if raw[p+1:p+9]!=b"\0\0\0\0\x80\0\x80\0" or len(slots)!=image_count+1:
                raise ValueError("delta tile or missing control")
            flags=raw[p+9]
            p+=10+((3 << ((flags & 7)+1)) if flags & 128 else 0)
            p=end_blocks(p+1); image_count+=1
        else: raise ValueError("unexpected GIF block")
    if image_count!=8 or len(slots)!=8 or p!=len(raw)-1 or raw[p]!=0x3b:
        raise ValueError("unexpected frame count or trailer")
    return slots


def repair(walk, preview):
    """Transfer only verified per-frame transparent indices; never use guessed matte."""
    left, right = gce_slots(walk), gce_slots(preview)
    if left!=right or len(walk)!=len(preview): raise ValueError("different frame layout")
    out=bytearray(walk); ref=bytearray(preview)
    for delay,index in left:
        if (walk[delay:delay+2],preview[delay:delay+2],walk[index])!=(b"\x0e\0",b"\x0f\0",0):
            raise ValueError("unexpected source timings/index")
        out[index]=preview[index]
        ref[delay:delay+2]=walk[delay:delay+2]
    if out!=ref: raise ValueError("source artwork differs outside verified fields")
    return bytes(out)


def decode(raw):
    with Image.open(io.BytesIO(raw)) as im:
        frames=[]
        for n in range(im.n_frames):
            im.seek(n); frames.append(im.convert("RGBA"))
        return frames


def iris(im, box):
    x0,y0,x1,y1 = box
    pts = [(x,y) for y in range(y0,y1) for x in range(x0,x1)
           if (lambda r,g,b: b > g+20 and b > r+40 and b > 105)(*im.getpixel((x,y))[:3])]
    if not 4 <= len(pts) <= 18:
        raise ValueError("iris landmark not found")
    return tuple(round(sum(p[k] for p in pts)/len(pts)) for k in (0,1))


def steps(pts):
    return [sum(abs(a-b) for a,b in zip(pts[i-1],p)) for i,p in enumerate(pts)]


def checker(size, dark=False):
    colors = ((61,61,65),(83,83,87)) if dark else ((224,218,205),(250,246,235))
    out = Image.new("RGB",size,colors[0]); d = ImageDraw.Draw(out)
    for y in range(0,size[1],8):
        for x in range(0,size[0],8):
            if (x//8+y//8)%2: d.rectangle((x,y,x+7,y+7),fill=colors[1])
    return out


def palette_frame(rgba):
    # Exact RGB mapping. Refuse an unrepresentable frame instead of requantizing it.
    pixels=list(rgba.get_flattened_data())
    colors=sorted({p[:3] for p in pixels if p[3]})
    if len(colors)>255 or any(p[3] not in (0,255) for p in pixels): raise ValueError("not GIF-safe")
    lut={color:i for i,color in enumerate(colors)}
    pal=[v for color in colors for v in color]
    p=Image.new("P",SIZE);p.putpalette(pal+[0]*(768-len(pal)))
    p.putdata([lut[p[:3]] if p[3] else 255 for p in pixels])
    return p


def export(folder, dest):
    data = get_inputs(folder)
    repaired=repair(data["walk.gif"],data["preview.gif"])
    source = decode(repaired)
    old, corrected, before, after = [], [], [], []
    for i, rgb in enumerate(source):
        m = rgb; p = iris(m,IRIS_WINDOWS[i]); before.append(p)
        dx,dy = 42-p[0],HOVER_Y[i]-p[1]
        box = m.getbbox()
        if not box or box[0]+dx < 1 or box[1]+dy < 1 or box[2]+dx > 127 or box[3]+dy > 127:
            raise ValueError("translation clips bird")
        n = Image.new("RGBA",SIZE); n.paste(m,(dx,dy))
        old.append(m); corrected.append(n); after.append((p[0]+dx,p[1]+dy))
    # The valid preview is still binary, not an original atlas with soft alpha.
    icon = Image.open(io.BytesIO(data["icon.png"])).convert("RGBA")
    truth = [v >= 128 for v in icon.getchannel("A").get_flattened_data()]
    mask = [bool(v) for v in old[0].getchannel("A").get_flattened_data()]
    overlap = sum(a and b for a,b in zip(truth,mask))
    union = sum(a or b for a,b in zip(truth,mask))
    receipt = {"schema":1,"sourceFilesSha256":SOURCES,"cells":8,"durationMs":PERIOD,
               "originalIris":[list(v) for v in before],"previewIris":[list(v) for v in after],
               "originalStepsManhattanIncludingWrap":steps(before),
               "previewStepsManhattanIncludingWrap":steps(after),
               "firstPoseAlphaComparison":{"referenceThreshold":128,"intersection":overlap,
                                          "union":union,"maskOnly":sum(b and not a for a,b in zip(truth,mask)),
                                          "referenceOnly":sum(a and not b for a,b in zip(truth,mask))},
               "changedWalkBytes":sum(a!=b for a,b in zip(repaired,data["walk.gif"])),
               "matchesPublishedPreviewAlpha":True,"originalAtlasRecovered":False,"runtimeTested":False}
    dest.mkdir(parents=True,exist_ok=True)
    (dest/"walk-repaired.gif").write_bytes(repaired)
    frames = [palette_frame(f) for f in corrected]
    frames[0].save(dest/"hover-review.gif",save_all=True,append_images=frames[1:],duration=PERIOD,
                   loop=0,transparency=255,background=255,disposal=2,optimize=False)
    sheet = Image.new("RGB",(8*128,2*128+32),"#312e2b")
    draw = ImageDraw.Draw(sheet)
    for row,(frames_,title) in enumerate(((decode(data["walk.gif"]),"Original 140ms export: opaque background, moving head"),(corrected,"Review hover: reference transparency, registered head; original wing poses"))):
        y = row*(128+16);draw.text((7,y+1),title,fill="#ffffff")
        for i,f in enumerate(frames_):
            cell = checker(SIZE,dark=(i%2==1))
            if f.mode == "RGBA": cell.paste(f,mask=f.getchannel("A"))
            else: cell.paste(f)
            sheet.paste(cell,(i*128,y+16))
    sheet.save(dest/"contact-sheet.png")
    (dest/"receipt.json").write_text(json.dumps(receipt,indent=2)+"\n")
    return corrected,receipt


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path,default=Path(__file__).resolve().parents[2]/"sprite-references"/"38")
    p.add_argument("--out",type=Path,default=Path(__file__).parent)
    args=p.parse_args(); export(args.source,args.out)
