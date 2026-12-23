"""Restore #40's transparent review loop from the pinned archived preview."""
from argparse import ArgumentParser
from hashlib import sha1
from pathlib import Path
from PIL import Image, ImageDraw, ImageSequence

PINS={"preview.gif":"208841759f7f50e4af5fba77c0708113041c1bbd","walk.gif":"923fb7c02680dd1115b514fcf0f7382d494c0d1c"}
ROOT=Path(__file__).resolve().parent
NEAREST=Image.Resampling.NEAREST
def parts(source):
    def read(name):
        f=source/name
        data=f.read_bytes()
        if sha1(f"blob {len(data)}\0".encode("ascii")+data).hexdigest()!=PINS[name]:
            raise ValueError("Expected exact public archived GIF: "+name)
        with Image.open(f) as gif:
            return [frame.convert("RGBA") for frame in ImageSequence.Iterator(gif)], gif.size
    a,size=read("preview.gif");b,size_b=read("walk.gif")
    if size!=size_b or size!=(128,128) or len(a)!=len(b) or len(a)!=8:
        raise ValueError("Archive pose pairing changed")
    # Require near-identical black composites: same poses, only slight GIF
    # quantization differences. Never remove colors based on black pixels.
    diffs=[]
    for clean,opaque in zip(a,b):
        black=Image.new("RGBA",size,(0,0,0,255))
        black.alpha_composite(clean)
        x,y=black.tobytes(),opaque.tobytes()
        diffs.append(sum(x[j:j+4]!=y[j:j+4] for j in range(0,len(x),4)))
        assert set(clean.getchannel("A").tobytes())=={0,255}
        assert all(opaque.getpixel(pt)[3]==255 and clean.getpixel(pt)[3]==0
                   for pt in ((0,0),(127,0),(0,127),(127,127)))
    if max(diffs)>8:
        raise ValueError("Archived transparent preview is not the same registered pose sequence")
    print("Max 8 accepted near-match pixels per comparison; actual",diffs)
    return a

def graphics_controls(data):
    """Read graphic control offsets while skipping compressed image sub-blocks."""
    if data[:6] not in (b"GIF87a",b"GIF89a") or len(data)<14:
        raise ValueError("Not a complete GIF")
    def palette_end(pos,flags):
        return pos+3*(1<<((flags&7)+1)) if flags&128 else pos
    def skip(pos):
        while pos<len(data):
            n=data[pos]; pos+=1
            if not n:return pos
            pos+=n
        raise ValueError("Unterminated GIF sub-block")
    pos=palette_end(13,data[10]); found=[]
    while pos<len(data):
        tag=data[pos]
        if tag==0x3b and pos==len(data)-1:return found
        if tag==0x21:
            if data[pos+1]==0xf9:
                if data[pos+2]!=4 or data[pos+7]!=0:
                    raise ValueError("Malformed graphics control")
                found.append((pos+4,pos+6))
            pos=skip(pos+2)
        elif tag==0x2c:
            pos=skip(palette_end(pos+10,data[pos+9])+1)
        else:raise ValueError(f"Unexpected GIF marker byte at {pos}")
    raise ValueError("GIF trailer is missing")

def lossless_native(source):
    transpar=(source/"preview.gif").read_bytes()
    opaque=(source/"walk.gif").read_bytes()
    a=graphics_controls(transpar);b=graphics_controls(opaque)
    assert a==b and len(a)==8
    count={j for j,(x,y) in enumerate(zip(transpar,opaque,strict=True)) if x!=y}
    assert count=={i for pair in a for i in pair}
    fixed=bytearray(opaque)
    for timing,alpha in a:
        assert int.from_bytes(opaque[timing:timing+2],"little")==14
        assert int.from_bytes(transpar[timing:timing+2],"little")==20
        assert opaque[alpha]==0 and transpar[alpha]!=0
        fixed[alpha]=transpar[alpha]
    assert {i for i,(x,y) in enumerate(zip(fixed,opaque,strict=True)) if x!=y}=={t for _,t in a}
    print("Native patch changed exactly 8 validated graphic-control transparency slots; original LZW payload and timing are byte-identical")
    return bytes(fixed)

def canonical(im):
    # GIF transparent RGB is a palette placeholder, not part of the artwork.
    RGBA=im.tobytes()
    return [tuple(RGBA[i:i+4]) if RGBA[i+3] else (0,0,0,0) for i in range(0,len(RGBA),4)]

def palettize(frame):
    px=canonical(frame)
    colors=sorted({p[:3] for p in px if p[3]})
    if len(colors)>255 or any(p[3] not in (0,255) for p in px):
        raise ValueError("A lossless single-frame GIF palette is not possible")
    lookup={c:i for i,c in enumerate(colors)}
    im=Image.new("P",frame.size)
    im.putpalette([k for c in colors for k in c]+[0]*(768-3*len(colors)))
    im.putdata([lookup[p[:3]] if p[3] else 255 for p in px])
    im.info["transparency"]=255
    return im

def verify(f, frames, scale):
    with Image.open(f) as g:
        assert (g.n_frames,g.info["loop"],g.size)==(8,0,(128*scale,128*scale))
        outputs=[]
        for i,fr in enumerate(ImageSequence.Iterator(g)):
            assert fr.info["duration"]==140
            a=canonical(fr.convert("RGBA"))
            assert a==canonical(frames[i].resize(g.size,NEAREST))
            outputs.append(a)
        steps=[sum(p!=q for p,q in zip(a,b)) for a,b in zip(outputs,outputs[1:]+outputs[:1])]
        assert min(steps)>0 and steps[-1]<=max(steps[:-1]),steps
        print(f.name,"verified 8×140ms; adjacent and wrap:",steps)

def render(frames, out, source):
    out.mkdir(parents=True,exist_ok=True)
    strip=Image.new("RGBA",(128*len(frames),128))
    grid=Image.new("RGB",(256*4,256*2),"#304052");d=ImageDraw.Draw(grid)
    for y in range(0,512,32):
        for x in range(0,1024,32):
            if (x//32+y//32)%2:d.rectangle((x,y,x+31,y+31),fill="#425365")
    for i,f in enumerate(frames):
        strip.paste(f,(i*128,0));scaled=f.resize((256,256),NEAREST)
        grid.paste(scaled,(256*(i%4),256*(i//4)),scaled)
    strip.save(out/"archive-walk-source.png")
    grid.save(out/"contact-sheet.png")
    (out/"transparent-walk-128px.gif").write_bytes(lossless_native(source))
    verify(out/"transparent-walk-128px.gif",frames,1)
    for s in (2,):
        ff=[palettize(f.resize((128*s,128*s),NEAREST)) for f in frames]
        path=out/f"transparent-walk-{128*s}px.gif"
        ff[0].save(path, save_all=True, append_images=ff[1:], optimize=False, loop=0,
                   duration=140, disposal=2, transparency=255, background=255,
                   include_color_table=True)
        verify(path,frames,s)

if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("source",type=Path,help="Path to pinned docs/sprite-references/40")
    p.add_argument("--output",type=Path,default=ROOT)
    p.add_argument("--verify",action="store_true")
    a=p.parse_args()
    f=parts(a.source)
    if a.verify:
        if (a.output/"transparent-walk-128px.gif").read_bytes()!=lossless_native(a.source):
            raise ValueError("Checked in native GIF is not the exact 8-byte alpha repair")
        for s in (1,2):verify(a.output/f"transparent-walk-{128*s}px.gif",f,s)
    else: render(f,a.output,a.source)

