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

CLIPS={"waddle":[140]*6,"fast-step":[90]*6,"doze":[420,280,560,280]}
GROUND={name:28 for name in CLIPS}
MASTER=("waddle",0)
def pose(name,k):
    p=Image.new("RGBA",(32,32)); d=ImageDraw.Draw(p); ink="#1f2a3b"
    rest=name=="doze"; wide=2 if name=="fast-step" else 1
    fx,nx,h=[(-2,1,0),(0,0,1),(2,-1,2),(1,-2,0),(0,0,-1),(-1,2,-2)][k] if not rest else (0,0,0)
    shift=int(rest or abs(h)==2)
    def body(x,col): d.polygon([(a,b+shift) for a,b in x],col,outline=ink)
    def foot(x,y,col):
        d.polygon([(x,y-2),(x+2,y-3),(x+5,y-2),(x+6,y),(x,y)],col,outline=ink)
        d.point((x+1,y-1),"#f9b765")
    near=int(not rest and fx<0); far=(1-near) if not rest and k in (1,2,4,5) else 0
    foot(16+fx*wide,27-far,"#915949")
    body([(20,13),(23,17),(26,20),(27,22),(24,23),(21,22)],"#3e5265")
    body([(7+h,12),(7+h,9),(9+h,6),(13+h,5),(17,6),(20,8),(21,13),(23,16),(24,21),(21,25),(17,26-shift),(12,25),(8,22),(7,18)],"#3e5265")
    d.line([(8+h,9+shift),(10+h,7+shift),(14,6+shift),(17,7+shift)],"#617b83")
    d.polygon([(8+h,11+shift),(10+h,10+shift),(13,11+shift),(14,13+shift),(12,16+shift),(15,17+shift),(17,20+shift),(18,24),(15,25),(11,24),(8,21),(8,15+shift)],"#f3e4bb")
    d.line([(15,24),(17,23),(17,21+shift)],"#b6c4b0",2)
    body([(7+h,11),(4+h,12),(3+h,13),(7+h,14)],"#d17749")
    d.point((5+h,12+shift),"#f9b765")
    if rest and k:
        d.line([(9,10+shift),(10,11+shift),(11,11+shift)],ink)
    else:
        d.rectangle((9+h,9+shift,11+h,11+shift),ink);d.point((9+h,9+shift),"#fff2cb")
    x,y=(((0,1),(0,0),(-1,0),(-1,1)) if rest else ((0,0),(1,-1),(2,0),(1,1),(0,2),(-1,1)))[k]
    body([(17,13),(20,14),(21+x,18+y),(20+x,22+y),(18+x,21+y),(17,17)],"#33465d")
    d.line([(18,15+shift),(19,16+shift)],"#617b83"); foot(9+nx*wide,27-near,"#d17749")
    return p

if __name__=="__main__":
    if sys.argv[1:] == ["--verify"]: verify()
    elif sys.argv[1:]: raise SystemExit("usage: render.py [--verify]")
    else: render(ROOT)

