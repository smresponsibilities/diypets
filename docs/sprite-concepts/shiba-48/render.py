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

CLIPS={"trot":[140]*6,"curl-rest":[420,280,560,280]}
GROUND={name:29 for name in CLIPS}
MASTER=("trot",0)
INK="#483837"
RUST="#ca824f"
CREAM="#f8d8a9"
SHADOW="#945742"
def pose(name,k):
    p=Image.new("RGBA",(32,32));d=ImageDraw.Draw(p);rest=name=="curl-rest"
    def poly(q,c):d.polygon(q,c,outline=INK)
    a,b=(0,0) if rest else ((-2,2),(0,1),(2,0),(1,-2),(0,-1),(-1,0))[k]
    for x,s in [(12,-a),(23,-b)]:
        poly([(x,19),(x+2,20),(x+s+2,26),(x+s+1,27),(x+s-2,28),(x+s-3,26)],SHADOW)
    if not rest:
        # Curled tail is a purposeful loop, linked to the rump at x=24.
        t=[0,0,1,1,0,-1][k]
        poly([(24,20),(26,17),(27,15),(26,12+t),(24,11+t),(22,12+t),
              (22,14+t),(24,14+t),(24,13+t),(25,14+t),(24,16),(22,17)],"#c67c4b")
        d.line([(26,13+t),(27,14+t),(27,15)],CREAM)
    z=(3,4,4,3)[k] if rest else 0
    poly([(10,16+z),(15,14+z),(22,14+z),(25,16+z),
          (26,20+z),(24,23+z//2),(20,24+z//2),(16,23+z//2),(12,23+z//2),(10,20+z//2)],RUST)
    d.line([(15,15+z),(20,15+z),(23,16+z)],"#e7a569")
    d.polygon([(13,20),(16,21),(22,21),(24,20),(23,22),(20,23),(14,22)],CREAM)
    y=(4,5,6,5)[k] if rest else 0
    poly([(5,13+y),(5,8+y),(6,6+y),(9,10+y),(11,10+y),(13,7+y),(14,8+y),
          (14,12+y),(15,15+y),(13,18+y),(10,20+y),(6,18+y),(3,17+y),(2,16+y),(4,15+y)],RUST)
    d.line([(6,8+y),(7,10+y)],"#a66c65")
    d.polygon([(6,14+y),(8,13+y),(9,15+y),(12,16+y),(11,18+y),(9,18+y),(5,17+y),(4,16+y)],CREAM)
    d.point((3,16+y),INK)
    if rest and k in (1,2):d.line([(7,13+y),(8,14+y),(9,14+y)],INK)
    else:d.rectangle((7,12+y,9,14+y),INK);d.point((7,12+y),"#fff0d4")
    for i,(x,s) in enumerate([(12,a),(22,b)]):
        y1=28-int(not rest and k%3==1+i)
        if rest:
            poly([(x-1,26),(x+2,26),(x+3,y1),(x-3,y1)],CREAM)
        else:
            poly([(x,21),(x+2,20),(x+s+1,y1-1),(x+s,y1),(x+s-2,y1),(x+s-2,y1-1)],CREAM)
    if rest:
        poly([(23,18),(26,18+z),(27,23),(25,26),(22,26),(20,24),(21,23),(23,24),(24,22),(22,21)],RUST)
        d.line([(23,25),(25,24),(26,22)],CREAM)
        if k==3:d.point((23,21),"#e1a575")
    return p

if __name__=="__main__":
    if sys.argv[1:] == ["--verify"]: verify()
    elif sys.argv[1:]: raise SystemExit("usage: render.py [--verify]")
    else: render(ROOT)

