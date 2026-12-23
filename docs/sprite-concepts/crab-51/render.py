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

CLIPS={"side-step":[140]*6,"tuck-rest":[420,280,560,280]}
GROUND={name:28 for name in CLIPS}
MASTER=("side-step",0)
def pose(name,k):
    p=Image.new("RGBA",(32,32)); d=ImageDraw.Draw(p); ink="#40263a"
    move=name=="side-step"; step=[(-2,2),(0,1),(2,0),(1,-1),(0,-2),(-1,0)][k] if move else (0,0)
    bob=[0,-1,-2,-1,0,1][k] if move else (0,1,1,0)[k]; s=0 if move else (1,1,2,2)[k]
    def poly(points,c): d.polygon(points,c,outline=ink)
    def leg(x,y,ex,g,col):
        pts=[(x,y),((x+ex)//2,y+4),(ex,g-1),(ex+1,g)]
        d.line(pts,ink,3);d.line(pts,col)
    for a,z in [(15,13),(20,19),(24,25)]: leg(a,18,z+step[0],24,"#70435d")
    leg(15,19,10+step[0],26 if k not in (2,3) or not move else 24,"#a44c5a")
    leg(21,19,23+step[1],26 if k not in (5,0) or not move else 24,"#ce6555")
    poly([(7,17),(9,12+s),(12,9+s),(16,8+s),(21,9+s),(24,11+s),(26,15),(25,18),(22,21),(17,22),(13,22),(8,20)],"#ce6555")
    d.line([(12,10+s),(16,9+s),(20,10+s)],"#f8ad7c")
    d.line([(16,21),(20,20),(23,18)],"#a84a57",2)
    for x,y in [(15,12),(19,11),(20,13),(22,14)]: d.point((x,y+s),"#ffe0a5" if x in (15,20) else "#cd8a80")
    poly([(8,14),(5,13),(4,10),(6,8-s),(8,9-s),(7,11),(9,11),(10,13)],"#a84a57")
    poly([(x+int(not move),y+bob) for x,y in [(11,16),(8,17),(7,15),(7,11),(5,12),(4,15),(3,13),(2,14),(2,17),(4,19),(7,20),(11,19)]],"#f8ad7c")
    d.line([(4,18+bob),(6,18+bob)],"#a84a57")
    for x,y in [(9,11+s),(12,8+s)]:
        d.line([(x+1,y+3),(x,y)],ink,2)
        if not move and k in (1,2): d.point((x,y+1),ink)
        else: d.rectangle((x-1,y-1,x+1,y+1),ink); d.point((x-1,y-1),"#fff0c9")
    return p

if __name__=="__main__":
    if sys.argv[1:] == ["--verify"]: verify()
    elif sys.argv[1:]: raise SystemExit("usage: render.py [--verify]")
    else: render(ROOT)

