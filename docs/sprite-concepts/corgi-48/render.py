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

CLIPS={"trot":[140]*6,"loaf":[420,280,560,280]}
GROUND={name:28 for name in CLIPS}
MASTER=("trot",0)
INK="#40313b"
GOLD="#d89159"
CREAM="#f5e7c8"
SHADOW="#9b5a43"
def pose(name,k):
    p=Image.new("RGBA",(32,32));d=ImageDraw.Draw(p);rest=name=="loaf"
    def poly(q,c): d.polygon(q,c,outline=INK)
    stride=((-2,2),(0,1),(2,0),(1,-2),(0,0),(-1,-1))[k] if not rest else (0,0)
    # Opposing short-leg contacts, never the tall Dog's stride.
    for x,s in [(11,-stride[0]),(23,-stride[1])]:
        poly([(x,21),(x+2,22),(x+s+1,26),(x+s-2,27),(x+s-3,26)],SHADOW)
    bodyshift=(3,4,4,3)[k] if rest else 0
    poly([(10,17+bodyshift),(14,15+bodyshift),(23,15+bodyshift),(26,17+bodyshift),
          (28,18+bodyshift),(28,21+bodyshift),(26,24+bodyshift//2),(23,25+bodyshift//2),(15,25+bodyshift//2),(12,23+bodyshift//2)],GOLD)
    d.polygon([(15,20),(18,22),(23,22),(25,21),(25,23),(23,24),(16,24),(13,22)],CREAM)
    d.line([(17,16+bodyshift),(21,16+bodyshift),(23,17+bodyshift)],"#efb276")
    d.line([(26,18),(27,19)],CREAM)
    hy=(2,3,4,3)[k] if rest else 0
    poly([(5,16+hy),(5,10+hy),(6,7+hy),(8,8+hy),(11,12+hy),
          (13,8+hy),(14,9+hy),(15,12+hy),(14,16+hy),(15,19+hy),
          (13,22+hy),(9,22+hy),(6,20+hy),(3,20+hy),(2,18+hy),(3,17+hy)],GOLD)
    d.line([(6,9+hy),(7,10+hy),(8,12+hy)],"#ac645a")
    d.line([(13,10+hy),(13,12+hy)],"#ad6453")
    d.polygon([(6,16+hy),(8,15+hy),(9,17+hy),(12,19+hy),(13,20+hy),
        (10,21+hy),(7,20+hy),(4,19+hy),(3,18+hy)],CREAM)
    d.point((3,18+hy),INK)
    if rest and k in (1,2):d.line([(7,15+hy),(8,16+hy),(9,15+hy)],INK)
    else:d.rectangle((7,14+hy,9,16+hy),INK);d.point((7,14+hy),"#fff3d1")
    for i,(x,s) in enumerate([(11,stride[0]),(23,stride[1])]):
        y=27-int(not rest and k%3==1+i)
        if rest:
            poly([(x-1,25),(x+3,25),(x+2,y),(x-3,y)],CREAM)
        else:
            poly([(x,22),(x+2,23),(x+s+2,y-1),(x+s+1,y),(x+s-2,y),(x+s-2,y-1)],CREAM)
    return p

if __name__=="__main__":
    if sys.argv[1:] == ["--verify"]: verify()
    elif sys.argv[1:]: raise SystemExit("usage: render.py [--verify]")
    else: render(ROOT)

