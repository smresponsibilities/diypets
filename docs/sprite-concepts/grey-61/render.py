from pathlib import Path
from tempfile import TemporaryDirectory
from PIL import Image, ImageDraw, ImageSequence
import sys
N=32
ROOT=Path(__file__).resolve().parent
K=Image.Resampling.NEAREST
C=("#293343","#39485b")
def tile(f,s):
    p=Image.new("RGB",(N*s,N*s),C[0]); d=ImageDraw.Draw(p)
    for y in range(8):
        for x in range(8):
            if (x+y)%2: d.rectangle((4*x*s,4*y*s,4*(x+1)*s-1,4*(y+1)*s-1),C[1])
    a=f.resize(p.size,K); p.paste(a,(0,0),a.getchannel("A")); return p
def render(out):
    m=pose(*MASTER); m.save(out/"master-32.png"); m.resize((128,128),K).save(out/"master-128.png")
    g=Image.new("RGB",(128*max(map(len,CLIPS.values())),128*len(CLIPS)),C[0])
    for j,(name,durations) in enumerate(CLIPS.items()):
        frames=[pose(name,k) for k in range(len(durations))]
        strip=Image.new("RGBA",(32*len(frames),32))
        for k,f in enumerate(frames): strip.paste(f,(32*k,0)); g.paste(tile(f,4),(128*k,128*j))
        strip.save(out/(name+"-strip.png"))
        for s in (1,2,4):
            f=[tile(fr,s) for fr in frames]
            f[0].save(out/f"{name}-{N*s}px.gif",save_all=True,append_images=f[1:],duration=durations,loop=0,disposal=2,optimize=False)
    g.save(out/"contact-sheet.png")
def verify():
    for name,durations in CLIPS.items():
        a=[pose(name,k) for k in range(len(durations))]
        blobs=[f.tobytes() for f in a]
        assert len(set(blobs))==len(a),(name,"duplicate pose")
        diff=[sum(x[i:i+4]!=y[i:i+4] for i in range(0,len(x),4)) for x,y in zip(blobs,blobs[1:]+blobs[:1])]
        assert diff[-1]<=max(diff[:-1])+8,(name,"wrap jump",diff)
        for f in a:
            l,t,r,b=f.getbbox()
            assert 0<l<r<N and 0<t<b<N and set(f.getchannel("A").tobytes())=={0,255}
            if name in GROUND: assert b==GROUND[name],(name,"ground",b)
        for s in (1,2,4):
            with Image.open(ROOT/f"{name}-{N*s}px.gif") as g:
                assert (g.n_frames,g.info["loop"])==(len(a),0)
                for k,fr in enumerate(ImageSequence.Iterator(g)):
                    assert fr.info["duration"]==durations[k]
                    assert fr.convert("RGB").tobytes()==tile(a[k],s).tobytes()
        print(name, "PASS",len(a),"poses, 3 decoded GIFs; adjacent + seam pixel changes:",diff)
    with TemporaryDirectory() as p:
        t=Path(p); render(t)
        for f in t.iterdir():
            with Image.open(f) as a,Image.open(ROOT/f.name) as b:
                assert (a.size,a.n_frames)==(b.size,b.n_frames)
                for k in range(a.n_frames):
                    a.seek(k); b.seek(k)
                    assert a.convert("RGBA").tobytes()==b.convert("RGBA").tobytes()
    print("PASS pixel-exact regeneration of every asset")

CLIPS={"perch-blink":[420,140,420,140],"wing-hop":[140]*6,"talk":[140]*4}
GROUND={"perch-blink":29,"talk":29}
MASTER=("perch-blink",0)
INK="#30384b"
SLATE="#85949e"
MILK="#eef1dd"
SHADOW="#5c7188"
RED="#c85a5d"
def pose(name,k):
    p=Image.new("RGBA",(32,32));d=ImageDraw.Draw(p)
    hop=name=="wing-hop"; talk=name=="talk"
    y=([0,1,3,4,3,1][k] if hop else 0)
    def v(points): return [(xx,yy-y) for xx,yy in points]
    def poly(points,c): d.polygon(v(points),c,outline=INK)
    poly([(19,17),(24,18),(26,21),(28,24),(27,26),(25,25),(23,26),(21,25),(19,23)],RED)
    poly([(12,8),(16,7),(19,9),(19,12),(22,15),(23,20),(22,23),
        (19,25),(15,25),(11,23),(9,20),(9,16),(8,13)],SLATE)
    d.polygon(v([(9,13),(9,11),(12,9),(15,9),(16,11),(15,15),(12,17),(10,16)]),MILK)
    if name=="perch-blink" and k in (1,3):d.line(v([(11,12),(12,13),(13,12)]),INK)
    else:
        d.rectangle((*v([(11,11)])[0],*v([(13,13)])[0]),INK);d.point(v([(11,11)])[0],"#fff5cd")
    poly([(9,12),(7,13),(5,15),(5,16),(6,17),(7,17),(7,15),(9,15)],"#4a4b58")
    open_beak=(0,1,2,1)[k] if talk else 0
    poly([(8,15),(8-open_beak,16+open_beak),(9,18+open_beak),(10,15)],"#544153" if open_beak else "#647683")
    if open_beak:d.point(v([(8,16+open_beak)])[0],"#d58f80" if k!=3 else "#ab6a7b")
    ext=([0,2,4,5,3,1][k] if hop else (0,1,1,0)[k] if not talk else 0)
    poly([(15,15),(18,14),(21+ext,16-ext),(23+ext,19-ext),(22+ext,21-ext),
         (20,23),(17,23),(15,20)],SHADOW)
    d.line(v([(17,17),(19,16),(21+ext,17-ext)]),"#adc1ba")
    for a,b,c in [(13,19,14),(15,21,16),(17,23,18)]:d.line(v([(a,b),(c,b)]),"#aebcb7")
    for f in (13,19):
        d.line(v([(f+1,24),(f,26),(f-1,27),(f+1,27)]),INK,2)
        d.line(v([(f,26),(f-1,27)]),"#cfb487")
    return p

if __name__=="__main__":
    if sys.argv[1:] == ["--verify"]: verify()
    elif sys.argv[1:]: raise SystemExit("usage: render.py [--verify]")
    else: render(ROOT)

