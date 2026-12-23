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

CLIPS={"flutter":[140]*8,"fold-in":[420,280,560,280]}
GROUND={}
MASTER=("flutter",3)
TOP=[(18,10),(18,7),(19,4),(22,3),(25,5),(27,9),(26,12),(23,12)]
TIP=[(29,13),(28,10),(28,8),(29,8),(29,11),(28,14),(27,15),(28,15)]
MID=[(24,15),(24,13),(25,12),(25,12),(25,13),(24,16),(22,17),(23,17)]
LOW=[(21,17),(22,16),(22,16),(22,16),(22,17),(21,18),(20,18),(20,18)]
FAR=[(3,13),(4,10),(5,8),(6,7),(7,8),(8,10),(8,12),(5,14)]
def pose(name,k):
    p=Image.new("RGBA",(32,32));d=ImageDraw.Draw(p)
    ink="#26273c"; deep="#4c4867"; lining="#bc88a5"; rest=name=="fold-in"
    def poly(x,col):d.polygon(x,col,outline=ink)
    if not rest:
        poly([(13,15),(9,10),FAR[k],(6,16),(9,15),(10,18),(13,18)],deep)
        d.line([(9,13),(10,15)],lining)
    else: poly([(14,14),(9,13),(6,14),(7,18),(9,18),(12,22),(16,20)],deep)
    poly([(9,11),(10,8),(11,5),(13,9),(15,10),(17,6),(18,10),(18,15),(21,18),(20,21),(18,23),(14,24),(11,22),(11,20),(8,18),(7,16),(7,14)],"#695b79")
    d.line([(10,10),(11,7),(12,10)],lining);d.line([(16,10),(17,8)],lining)
    d.polygon([(8,14),(11,12),(13,13),(13,16),(12,18),(9,18),(8,17)],lining)
    if rest and k in (1,2):d.line([(9,14),(10,15),(11,15)],ink)
    else:d.rectangle((9,13,11,15),ink);d.point((9,13),"#fff0cd")
    d.point((8,16),ink);d.line([(14,23),(13,25),(15,25)],ink);d.line([(17,23),(17,24),(19,24)],ink)
    if not rest:
        t,q,m,l=TOP[k],TIP[k],MID[k],LOW[k]
        poly([(16,14),t,q,m,(m[0]-2,m[1]-1),l,(l[0]-2,l[1]-1),(18,21),(15,19)],deep)
        d.line([(17,15),(t[0]+1,t[1]+2),(q[0]-1,q[1]-1)],lining)
        d.line([(18,16),(m[0]-1,m[1]-1)],"#92739a");d.point((17,15),"#e7b6a0")
    else:
        i=(0,1,2,1)[k]
        poly([(16,14),(20,12+i),(22,14+i),(23,17),(20,19),(20,22),(17,24),(14,23),(15,19)],deep)
        d.line([(16,16),(20,14+i),(21,16+i)],lining)
    return p

if __name__=="__main__":
    if sys.argv[1:] == ["--verify"]: verify()
    elif sys.argv[1:]: raise SystemExit("usage: render.py [--verify]")
    else: render(ROOT)

